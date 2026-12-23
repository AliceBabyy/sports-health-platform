-- 2026-12-23 统一文件模块（/file）：files 表（图片元数据；字节存放在宿主机 uploads 目录）
-- 幂等 DDL：可重复执行；不修改既有表与数据。
CREATE TABLE IF NOT EXISTS public.files (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    purpose VARCHAR(32) NOT NULL DEFAULT 'other',
    storage_key VARCHAR(160) NOT NULL,
    thumb_key VARCHAR(160) NOT NULL DEFAULT '',
    mime VARCHAR(32) NOT NULL DEFAULT 'image/webp',
    size_bytes INTEGER NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    sha256 VARCHAR(64) NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_files_storage_key
    ON public.files (storage_key);

CREATE INDEX IF NOT EXISTS ix_files_user_created
    ON public.files (user_id, created_at);

COMMENT ON TABLE public.files IS '统一文件模块：用户上传文件元数据（原图与缩略图 key、尺寸、哈希）';
COMMENT ON COLUMN public.files.id IS '主键';
COMMENT ON COLUMN public.files.user_id IS '上传用户 FK，删除账号时级联删除';
COMMENT ON COLUMN public.files.purpose IS '用途：body_photo 身材照片 / diet_photo 饮食照片 / training_photo 训练照片 / exercise_photo 动作库图片 / avatar 头像 / other 其他';
COMMENT ON COLUMN public.files.storage_key IS '原图对象 key（YYYY/MM/<uuid>.webp）';
COMMENT ON COLUMN public.files.thumb_key IS '缩略图对象 key（YYYY/MM/<uuid>-thumb.webp）';
COMMENT ON COLUMN public.files.mime IS 'MIME 类型（统一为 image/webp）';
COMMENT ON COLUMN public.files.size_bytes IS '原图字节数';
COMMENT ON COLUMN public.files.width IS '原图宽 px';
COMMENT ON COLUMN public.files.height IS '原图高 px';
COMMENT ON COLUMN public.files.sha256 IS '原图（WebP）内容 sha256';
COMMENT ON COLUMN public.files.created_at IS '上传时间';