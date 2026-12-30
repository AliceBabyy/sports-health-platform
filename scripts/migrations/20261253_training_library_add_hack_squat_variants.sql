-- 20261253 健身动作库补充哈克深蹲、反哈克深蹲并统一常用动作名称
-- 1) 将官方动作「器械坐姿飞鸟」统一命名为「蝴蝶飞鸟机」，旧名保留在别名中；同步别名与内容；
-- 2) 将官方动作「超伸」统一命名为「山羊挺身」，旧名保留在别名中；同步别名与内容；
-- 3) 幂等补充官方动作「哈克深蹲」（3_star）与「反哈克深蹲」（2_star）。
-- 仅更新/插入 owner_user_id IS NULL 的官方动作，不触碰用户自定义动作；不新增/删除表或列。
-- 幂等：重命名带目标不存在判断，重跑仅同步同一结果；新增按名称 NOT EXISTS；整份迁移单事务提交。

BEGIN;

-- 1) 蝴蝶机夹胸：器械坐姿飞鸟 → 蝴蝶飞鸟机
UPDATE training_library
SET name = '蝴蝶飞鸟机',
    alias = 'lever seated fly / 器械坐姿飞鸟 / 蝴蝶机夹胸 / 蝴蝶机飞鸟 / pec deck fly',
    target_muscles = '胸大肌（主），三角肌前束、肱二头肌短头（协同）',
    equipment = '固定器械（蝴蝶机/蝴蝶飞鸟机）。',
    steps = '调整座椅高度，使手柄与胸部中段大致同高，背部贴紧靠垫，双脚踩实；双手握住手柄，肘部微屈并保持固定角度；以胸肌发力将双臂沿弧线向身体中线合拢，在胸前挤压停顿，再控制打开至胸肌有拉伸感。',
    cues = '保持肩胛后缩下沉、不要耸肩；肘部微屈固定，不要变成推举；合拢时胸肌发力，打开时控制幅度避免拉扯肩前侧。',
    common_mistakes = '重量过大用手臂猛夹；耸肩；肘部大幅屈伸变成推胸；打开幅度过大导致肩前侧不适。',
    alternatives = '绳索夹胸、哑铃飞鸟、器械推胸；作为胸部孤立收尾动作，新手也可用轻重量学习胸部发力。',
    notes = '常见叫法：器械坐姿飞鸟、蝴蝶机夹胸、蝴蝶机飞鸟、蝴蝶飞鸟机。'
WHERE owner_user_id IS NULL
  AND name = '器械坐姿飞鸟'
  AND NOT EXISTS (
      SELECT 1 FROM training_library AS existing
      WHERE existing.owner_user_id IS NULL
        AND existing.name = '蝴蝶飞鸟机'
  );

-- 目标名称已存在时同步别名与内容（重跑幂等）
UPDATE training_library
SET alias = 'lever seated fly / 器械坐姿飞鸟 / 蝴蝶机夹胸 / 蝴蝶机飞鸟 / pec deck fly',
    target_muscles = '胸大肌（主），三角肌前束、肱二头肌短头（协同）',
    equipment = '固定器械（蝴蝶机/蝴蝶飞鸟机）。',
    steps = '调整座椅高度，使手柄与胸部中段大致同高，背部贴紧靠垫，双脚踩实；双手握住手柄，肘部微屈并保持固定角度；以胸肌发力将双臂沿弧线向身体中线合拢，在胸前挤压停顿，再控制打开至胸肌有拉伸感。',
    cues = '保持肩胛后缩下沉、不要耸肩；肘部微屈固定，不要变成推举；合拢时胸肌发力，打开时控制幅度避免拉扯肩前侧。',
    common_mistakes = '重量过大用手臂猛夹；耸肩；肘部大幅屈伸变成推胸；打开幅度过大导致肩前侧不适。',
    alternatives = '绳索夹胸、哑铃飞鸟、器械推胸；作为胸部孤立收尾动作，新手也可用轻重量学习胸部发力。',
    notes = '常见叫法：器械坐姿飞鸟、蝴蝶机夹胸、蝴蝶机飞鸟、蝴蝶飞鸟机。'
WHERE owner_user_id IS NULL
  AND name = '蝴蝶飞鸟机';

-- 2) 背伸展：超伸 → 山羊挺身
UPDATE training_library
SET name = '山羊挺身',
    alias = 'hyperextension / 超伸 / 背伸展 / back extension',
    target_muscles = '竖脊肌（主），臀大肌、腘绳肌（协同）',
    equipment = '自重、山羊挺身凳或罗马椅。',
    steps = '调整山羊挺身凳（罗马椅），让大腿前侧贴在垫上、脚跟固定；双臂交叉放胸前或双手轻放脑后；保持背部中立，屈髋将上身缓慢前倾至腘绳肌有拉伸感，再夹臀伸髋抬起上身至躯干与双腿成直线，不要过度后仰。',
    cues = '动作来自髋关节屈伸而不是弯腰；顶端夹臀，避免腰椎过度后伸；幅度以背部不圆弓、腰部无不适为限。',
    common_mistakes = '顶端过度后仰；弓背起身；用惯性甩动；幅度过大导致腰部压力过大。',
    alternatives = '反向超伸（平板凳）、罗马尼亚硬拉、臀推与臀桥；腰部敏感时缩小幅度或改做臀桥。',
    notes = '常见叫法还有超伸、背伸展。'
WHERE owner_user_id IS NULL
  AND name = '超伸'
  AND NOT EXISTS (
      SELECT 1 FROM training_library AS existing
      WHERE existing.owner_user_id IS NULL
        AND existing.name = '山羊挺身'
  );

-- 目标名称已存在时同步别名与内容（重跑幂等）
UPDATE training_library
SET alias = 'hyperextension / 超伸 / 背伸展 / back extension',
    target_muscles = '竖脊肌（主），臀大肌、腘绳肌（协同）',
    equipment = '自重、山羊挺身凳或罗马椅。',
    steps = '调整山羊挺身凳（罗马椅），让大腿前侧贴在垫上、脚跟固定；双臂交叉放胸前或双手轻放脑后；保持背部中立，屈髋将上身缓慢前倾至腘绳肌有拉伸感，再夹臀伸髋抬起上身至躯干与双腿成直线，不要过度后仰。',
    cues = '动作来自髋关节屈伸而不是弯腰；顶端夹臀，避免腰椎过度后伸；幅度以背部不圆弓、腰部无不适为限。',
    common_mistakes = '顶端过度后仰；弓背起身；用惯性甩动；幅度过大导致腰部压力过大。',
    alternatives = '反向超伸（平板凳）、罗马尼亚硬拉、臀推与臀桥；腰部敏感时缩小幅度或改做臀桥。',
    notes = '常见叫法还有超伸、背伸展。'
WHERE owner_user_id IS NULL
  AND name = '山羊挺身';

-- 3) 幂等补充哈克深蹲与反哈克深蹲（仅官方动作）
INSERT INTO training_library (
    owner_user_id, name, alias, category, popularity, body_part, movement_pattern,
    target_muscles, equipment, steps, cues, common_mistakes, alternatives, notes,
    images, source
)
SELECT NULL,
       '哈克深蹲',
       'Hack Squat / 器械哈克深蹲 / 哈克深蹲机',
       '力量',
       '3_star',
       '下肢',
       '膝主导',
       '股四头肌（主），臀大肌、腘绳肌（协同）。',
       '固定器械（哈克深蹲机）。',
       '背部与臀部贴紧靠垫，双肩抵住肩垫，双脚与肩同宽踩在踏板中部，脚尖略外展；屈髋屈膝控制下降至大腿接近平行或略低，保持腰背贴靠，再通过全脚掌发力蹬起至膝盖接近伸直但不锁死。',
       '膝盖与脚尖方向一致；臀部全程贴紧靠垫；下降深度以腰背不卷起为限；顶端不要锁死膝关节。',
       '站位过高或过低导致膝盖压力过大；膝盖内扣；臀部离开靠垫；下放过深使腰部卷起；顶端猛蹬锁膝。',
       '腿举、史密斯机深蹲、杠铃深蹲、钟摆深蹲；腰背不适或深蹲稳定性不足时可作为下肢主项。',
       '',
       '[]'::jsonb,
       'official'
WHERE NOT EXISTS (
    SELECT 1 FROM training_library AS existing
    WHERE existing.owner_user_id IS NULL
      AND existing.name = '哈克深蹲'
);

INSERT INTO training_library (
    owner_user_id, name, alias, category, popularity, body_part, movement_pattern,
    target_muscles, equipment, steps, cues, common_mistakes, alternatives, notes,
    images, source
)
SELECT NULL,
       '反哈克深蹲',
       'Reverse Hack Squat / 反向哈克深蹲 / 反向哈克深蹲机',
       '力量',
       '2_star',
       '臀部',
       '膝主导',
       '臀大肌、股四头肌（主），腘绳肌、内收肌（协同）。',
       '固定器械（哈克深蹲机，反向站位）。',
       '背对靠垫站在哈克深蹲机上，双脚踩在踏板较高位置并略宽于肩，脚尖稍外展；屈髋屈膝向后下蹲，保持躯干贴近靠垫，下降至大腿接近平行或可控深度，再通过脚跟和全脚掌发力站起。',
       '脚位偏高、站距略宽更偏臀腿；膝盖与脚尖同向；背部贴紧靠垫；下蹲时保持核心收紧，避免骨盆卷曲。',
       '脚位过低变成普通哈克深蹲；膝盖内扣；下蹲过深导致腰背离开靠垫；用膝盖或脚尖代偿发力。',
       '哈克深蹲、腿举、史密斯机深蹲、罗马尼亚硬拉；侧重臀部时选择反哈克深蹲或宽站距高脚位腿举。',
       '',
       '[]'::jsonb,
       'official'
WHERE NOT EXISTS (
    SELECT 1 FROM training_library AS existing
    WHERE existing.owner_user_id IS NULL
      AND existing.name = '反哈克深蹲'
);

COMMIT;
