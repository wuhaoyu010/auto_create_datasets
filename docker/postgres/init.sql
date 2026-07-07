-- 任务表
CREATE TABLE tasks (
    id VARCHAR(36) PRIMARY KEY,
    template VARCHAR(50) NOT NULL,
    status VARCHAR(20) NOT NULL,
    background_ref TEXT,
    object_ref TEXT,
    result_ref TEXT,
    context_version INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP,
    error_message TEXT,
    review_score FLOAT,
    review_issues TEXT
);

-- 素材表
CREATE TABLE assets (
    id VARCHAR(36) PRIMARY KEY,
    png_ref TEXT NOT NULL,
    refined_mask_ref TEXT,
    category VARCHAR(50) NOT NULL,
    source VARCHAR(50) NOT NULL,
    source_dataset VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 背景图表
CREATE TABLE backgrounds (
    id VARCHAR(36) PRIMARY KEY,
    image_ref TEXT NOT NULL,
    scene_tags TEXT[],
    source VARCHAR(50) NOT NULL,
    source_dataset VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 模板表
CREATE TABLE templates (
    name VARCHAR(50) PRIMARY KEY,
    nodes TEXT[] NOT NULL,
    category VARCHAR(50) NOT NULL,
    config YAML,
    version VARCHAR(10) DEFAULT 'v1',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 复核表
CREATE TABLE reviews (
    id VARCHAR(36) PRIMARY KEY,
    task_id VARCHAR(36) REFERENCES tasks(id),
    decision VARCHAR(20) NOT NULL,
    reviewer VARCHAR(100),
    comment TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 索引
CREATE INDEX idx_tasks_status ON tasks(status);
CREATE INDEX idx_assets_category ON assets(category);
CREATE INDEX idx_backgrounds_source ON backgrounds(source);