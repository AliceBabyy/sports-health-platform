-- 用户头像：关联统一文件表 files.id；文件删除或用户删除时自动置空，未设置时前端显示昵称首字
ALTER TABLE public.users
    ADD COLUMN IF NOT EXISTS avatar_file_id integer;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'fk_users_avatar_file'
    ) THEN
        ALTER TABLE public.users
            ADD CONSTRAINT fk_users_avatar_file
            FOREIGN KEY (avatar_file_id) REFERENCES public.files(id) ON DELETE SET NULL;
    END IF;
END $$;

COMMENT ON COLUMN public.users.avatar_file_id IS '头像文件 FK（files.id，用途 avatar）；为空时显示昵称首字';