"""昨日饮食报告表（一天一条）：确定性事实快照 + 清洗后的结构化报告 + 生成元信息。

与每日训练建议同属「离线单次结构化调用」：不写 agent 会话，不进 LangGraph checkpointer。
不设软删除：页面按日期回看，重新生成覆盖同一行。
"""
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from database import Base

STATUS_GENERATING = "generating"
STATUS_READY = "ready"
STATUS_FAILED = "failed"
REPORT_STATUSES = (STATUS_GENERATING, STATUS_READY, STATUS_FAILED)

GROUP_ESSENTIAL = "essential"
GROUP_CONDITIONAL = "conditionally_essential"
GROUP_BENEFICIAL = "beneficial"
GROUP_OTHER = "other"
GROUP_ORDER = (GROUP_ESSENTIAL, GROUP_CONDITIONAL, GROUP_BENEFICIAL, GROUP_OTHER)
GROUP_LABELS = {
    GROUP_ESSENTIAL: "必需营养素",
    GROUP_CONDITIONAL: "条件必需营养素",
    GROUP_BENEFICIAL: "非必需但有益",
    GROUP_OTHER: "其他",
}
GROUP_DESCS = {
    GROUP_ESSENTIAL: "维生素与矿物质 · 根据昨天吃的东西，挑值得说几句的几项",
    GROUP_CONDITIONAL: "精氨酸、谷氨酰胺、胆碱、部分脂肪酸 · 平时能合成，强度大或恢复期才需要多留意",
    GROUP_BENEFICIAL: "膳食纤维 / 短链脂肪酸、多酚等植物化学物、益生菌与益生元、咖啡因 / 硝酸盐、EPA / DHA · 不是必需，有更好",
    GROUP_OTHER: "酒精 · 有额外热量代价，不算有益摄入",
}

# 状态词 → 页面轻标签配色（只用中性灰 / 薄荷绿 / 浅琥珀，不用红色）
LEVELS = ("充足", "适中", "偏少", "略高", "偏高", "有摄入", "未摄入", "无法判断")
LEVEL_TONES = {
    "充足": "good",
    "达标": "good",
    "有摄入": "good",
    "适中": "gray",
    "未摄入": "gray",
    "无法判断": "gray",
    "偏少": "warn",
    "偏低": "warn",
    "略高": "warn",
    "偏高": "warn",
}

MACRO_KEYS = ("energy_kcal", "protein_g", "fat_g", "carb_g")
MACRO_LABELS = {
    "energy_kcal": "热量",
    "protein_g": "蛋白质",
    "fat_g": "脂肪",
    "carb_g": "碳水",
}
MACRO_UNITS = {"energy_kcal": "kcal", "protein_g": "g", "fat_g": "g", "carb_g": "g"}
MACRO_LEVELS = ("达标", "偏少", "略高", "偏高", "偏低", "无法判断")
MACRO_ORDER = ("energy_kcal", "protein_g", "carb_g", "fat_g")

SOURCES = ("library", "ai", "supplement", "mixed")
CONFIDENCES = ("high", "medium", "low")


class DietDailyReport(Base):
    """昨日饮食报告主表：同一用户同一天一行。"""

    __tablename__ = "diet_daily_reports"
    __table_args__ = (
        UniqueConstraint("user_id", "report_date", name="uq_diet_daily_reports_user_date"),
        CheckConstraint(
            "status IN ('generating', 'ready', 'failed')",
            name="ck_diet_daily_reports_status",
        ),
        Index("ix_diet_daily_reports_user_date", "user_id", "report_date"),
        {"comment": "昨日饮食报告（AI；一天一条，事实快照 + 结构化报告）"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        comment="用户 FK，删除账号时级联删除",
    )
    report_date: Mapped[date] = mapped_column(
        Date, nullable=False, comment="被分析的饮食日（通常为生成日的昨天）"
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=STATUS_GENERATING,
        server_default=STATUS_GENERATING,
        comment="状态：generating / ready / failed",
    )
    content: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
        comment="清洗后的结构化报告 JSON（summary / macro / groups / highlights / suggestions / caveats）",
    )
    facts: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
        comment="生成时的确定性事实快照（目标、摄入、餐次明细、补剂、食物库核算微量池、参考值）",
    )
    data_hash: Mapped[str] = mapped_column(
        String(64), nullable=False, default="", comment="facts 的 SHA-256，用于幂等与陈旧检测"
    )
    model_name: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="生成所用模型别名")
    prompt_version: Mapped[str | None] = mapped_column(
        String(48), nullable=True, comment="提示词版本 ID（如 diet_daily_report.v1）"
    )
    generation_ms: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0", comment="模型耗时 ms"
    )
    attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0", comment="生成尝试次数（失败重试上限用）"
    )
    error_code: Mapped[str | None] = mapped_column(String(48), nullable=True, comment="失败错误码")
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True, comment="失败信息")
    generated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="生成完成时间"
    )
    viewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="用户最近查看时间；新生成时清空，未查看新报告时页面显示未读标识",
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), comment="创建时间")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        comment="更新时间（ORM onupdate 自动刷新；也用于判断 generating 是否卡死）",
    )