-- AI 会话图片理解（2026-12-30）：files.purpose 新增 chat_image（对话消息附图，先经 /file/upload 落盘，消息只存 file_id）。
-- 仅更新列注释，幂等可重复执行；不改动任何表结构、列与数据。

COMMENT ON COLUMN public.files.purpose IS '用途：body_photo 身材照片 / diet_photo 饮食照片 / training_photo 训练照片 / exercise_photo 动作库图片 / avatar 头像 / chat_image 对话图片 / other 其他';