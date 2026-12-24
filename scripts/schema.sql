-- ============================================================
-- [AUTO-GENERATED] 本文件由 scripts/dump_schema.ps1 从服务器导出，请勿手工编辑。
-- 结构变更请写 scripts/migrations/*.sql，部署后重新运行本脚本刷新。
-- 用途：从零建库时执行 psql -f scripts/schema.sql。
-- ============================================================

-- pgvector 扩展：pg_dump --schema=public 不会导出扩展，这里显式补上，
-- 否则 notes/note_chunks 等含 vector 列的表会报 type "public.vector" does not exist。
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;

--
-- PostgreSQL database dump
--


-- Dumped from database version 16.16 (Debian 16.16-1.pgdg13+1)
-- Dumped by pg_dump version 16.16 (Debian 16.16-1.pgdg13+1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: public; Type: SCHEMA; Schema: -; Owner: -
--



--
-- Name: SCHEMA public; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA public IS 'standard public schema';


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: agent_chat_defaults; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_chat_defaults (
    id integer NOT NULL,
    tool_grants jsonb,
    skill_grants jsonb,
    updated_by integer,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    knowledge_grants jsonb,
    CONSTRAINT ck_agent_chat_defaults_singleton CHECK ((id = 1))
);


--
-- Name: TABLE agent_chat_defaults; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.agent_chat_defaults IS '普通会话默认工具/技能配置（单行，id=1；不是角色）';


--
-- Name: COLUMN agent_chat_defaults.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_chat_defaults.id IS '固定主键 1';


--
-- Name: COLUMN agent_chat_defaults.tool_grants; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_chat_defaults.tool_grants IS '普通会话可用工具白名单 JSON；NULL=全部工具，空数组=不使用工具';


--
-- Name: COLUMN agent_chat_defaults.skill_grants; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_chat_defaults.skill_grants IS '普通会话可用平台技能白名单 JSON；NULL=全部平台技能，空数组=不使用技能';


--
-- Name: COLUMN agent_chat_defaults.updated_by; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_chat_defaults.updated_by IS '最后修改的管理员 user_id';


--
-- Name: COLUMN agent_chat_defaults.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_chat_defaults.created_at IS '创建时间';


--
-- Name: COLUMN agent_chat_defaults.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_chat_defaults.updated_at IS '更新时间';


--
-- Name: COLUMN agent_chat_defaults.knowledge_grants; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_chat_defaults.knowledge_grants IS '普通会话可用内置知识库白名单 JSON 数组（kb_key）；NULL=全部启用知识库，空数组=不使用知识库';


--
-- Name: agent_conversations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_conversations (
    id integer NOT NULL,
    user_id integer NOT NULL,
    title character varying(64) DEFAULT '新会话'::character varying NOT NULL,
    model_name character varying(64),
    thread_id uuid NOT NULL,
    last_message_at timestamp without time zone,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    persona_id integer,
    persona_version_no integer,
    pinned boolean DEFAULT false NOT NULL,
    CONSTRAINT ck_agent_conversations_persona CHECK (((persona_id IS NULL) = (persona_version_no IS NULL)))
);


--
-- Name: TABLE agent_conversations; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.agent_conversations IS 'AI Agent 会话（元数据 + LangGraph thread_id + 角色绑定；消息由 checkpointer 管理）';


--
-- Name: COLUMN agent_conversations.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_conversations.id IS '主键';


--
-- Name: COLUMN agent_conversations.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_conversations.user_id IS '用户 FK，删除账号时级联删除';


--
-- Name: COLUMN agent_conversations.title; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_conversations.title IS '会话标题（首条消息取前 12 字，默认新会话）';


--
-- Name: COLUMN agent_conversations.model_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_conversations.model_name IS '会话级模型（可空，用默认模型）';


--
-- Name: COLUMN agent_conversations.thread_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_conversations.thread_id IS 'LangGraph 线程 ID（checkpointer 键）';


--
-- Name: COLUMN agent_conversations.last_message_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_conversations.last_message_at IS '最近消息时间（列表排序冗余）';


--
-- Name: COLUMN agent_conversations.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_conversations.created_at IS '创建时间';


--
-- Name: COLUMN agent_conversations.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_conversations.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: COLUMN agent_conversations.persona_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_conversations.persona_id IS '角色会话绑定的角色 FK；普通会话为空，创建后不可切换';


--
-- Name: COLUMN agent_conversations.persona_version_no; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_conversations.persona_version_no IS '创建会话时绑定的角色版本号，保证历史会话不随角色改版漂移';


--
-- Name: COLUMN agent_conversations.pinned; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_conversations.pinned IS '是否置顶；置顶会话排在未置顶之前';


--
-- Name: agent_conversations_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.agent_conversations_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: agent_conversations_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.agent_conversations_id_seq OWNED BY public.agent_conversations.id;


--
-- Name: agent_persona_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_persona_versions (
    id integer NOT NULL,
    persona_id integer NOT NULL,
    version_no integer NOT NULL,
    definition jsonb NOT NULL,
    definition_hash character varying(64) DEFAULT ''::character varying NOT NULL,
    validation jsonb,
    created_by integer,
    published_at timestamp without time zone,
    created_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE agent_persona_versions; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.agent_persona_versions IS 'AI 角色版本（人设提示词定义与发布快照）';


--
-- Name: COLUMN agent_persona_versions.persona_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_persona_versions.persona_id IS '角色 FK，删除角色时级联删除';


--
-- Name: COLUMN agent_persona_versions.version_no; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_persona_versions.version_no IS '版本号，从 1 递增';


--
-- Name: COLUMN agent_persona_versions.definition; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_persona_versions.definition IS '角色定义 JSON：{schema_version, prompt}';


--
-- Name: COLUMN agent_persona_versions.definition_hash; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_persona_versions.definition_hash IS '定义 SHA-256，便于审计';


--
-- Name: COLUMN agent_persona_versions.validation; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_persona_versions.validation IS '最近一次校验结果（errors/warnings）';


--
-- Name: COLUMN agent_persona_versions.created_by; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_persona_versions.created_by IS '创建人 user_id';


--
-- Name: COLUMN agent_persona_versions.published_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_persona_versions.published_at IS '生效时间；NULL 表示草稿';


--
-- Name: COLUMN agent_persona_versions.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_persona_versions.created_at IS '创建时间';


--
-- Name: agent_persona_versions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.agent_persona_versions ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.agent_persona_versions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: agent_personas; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_personas (
    id integer NOT NULL,
    scope character varying(16) NOT NULL,
    owner_user_id integer,
    persona_key character varying(48) NOT NULL,
    name character varying(48) NOT NULL,
    description character varying(200) DEFAULT ''::character varying NOT NULL,
    status character varying(16) DEFAULT 'active'::character varying NOT NULL,
    sort_order integer DEFAULT 0 NOT NULL,
    current_version_no integer,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    tool_grants jsonb,
    skill_grants jsonb,
    knowledge_grants jsonb,
    CONSTRAINT ck_agent_personas_owner CHECK (((((scope)::text = 'system'::text) AND (owner_user_id IS NULL)) OR (((scope)::text = 'user'::text) AND (owner_user_id IS NOT NULL)))),
    CONSTRAINT ck_agent_personas_scope CHECK (((scope)::text = ANY (ARRAY[('system'::character varying)::text, ('user'::character varying)::text]))),
    CONSTRAINT ck_agent_personas_status CHECK (((status)::text = ANY (ARRAY[('active'::character varying)::text, ('disabled'::character varying)::text])))
);


--
-- Name: TABLE agent_personas; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.agent_personas IS 'AI 角色（平台内置只读 + 用户私有自定义提示词角色）';


--
-- Name: COLUMN agent_personas.scope; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_personas.scope IS '归属：system / user';


--
-- Name: COLUMN agent_personas.owner_user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_personas.owner_user_id IS '用户角色归属；平台内置角色为空';


--
-- Name: COLUMN agent_personas.persona_key; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_personas.persona_key IS '稳定键，供种子幂等与后续工具授权使用';


--
-- Name: COLUMN agent_personas.name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_personas.name IS '角色显示名';


--
-- Name: COLUMN agent_personas.description; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_personas.description IS '角色定位，供列表展示与人设段渲染';


--
-- Name: COLUMN agent_personas.status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_personas.status IS '状态：active / disabled（停用后不可新建角色会话，已有会话仍可继续）';


--
-- Name: COLUMN agent_personas.sort_order; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_personas.sort_order IS '平台角色排序；用户角色不参与';


--
-- Name: COLUMN agent_personas.current_version_no; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_personas.current_version_no IS '当前生效版本号；未发布为空';


--
-- Name: COLUMN agent_personas.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_personas.created_at IS '创建时间';


--
-- Name: COLUMN agent_personas.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_personas.updated_at IS '更新时间';


--
-- Name: COLUMN agent_personas.tool_grants; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_personas.tool_grants IS '角色可用工具白名单 JSON 数组；NULL=全部已注册工具，空数组=不使用工具';


--
-- Name: COLUMN agent_personas.skill_grants; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_personas.skill_grants IS '角色可用平台技能白名单 JSON 数组；NULL=全部平台技能，空数组=不使用技能';


--
-- Name: COLUMN agent_personas.knowledge_grants; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_personas.knowledge_grants IS '角色可用内置知识库白名单 JSON 数组（kb_key）；NULL=全部启用知识库，空数组=不使用知识库';


--
-- Name: agent_personas_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.agent_personas ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.agent_personas_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: agent_skill_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_skill_runs (
    id integer NOT NULL,
    skill_id integer NOT NULL,
    version_no integer NOT NULL,
    user_id integer NOT NULL,
    conversation_id integer,
    trigger character varying(16) DEFAULT 'model'::character varying NOT NULL,
    status character varying(16) NOT NULL,
    error_code character varying(48),
    error_message character varying(500),
    args jsonb,
    parse jsonb,
    sample_size integer DEFAULT 0 NOT NULL,
    duration_ms integer DEFAULT 0 NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE agent_skill_runs; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.agent_skill_runs IS 'AI 技能运行审计（参数解析、执行结果、失败与配额）';


--
-- Name: COLUMN agent_skill_runs.skill_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_runs.skill_id IS '技能 FK';


--
-- Name: COLUMN agent_skill_runs.version_no; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_runs.version_no IS '执行版本号';


--
-- Name: COLUMN agent_skill_runs.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_runs.user_id IS '调用用户';


--
-- Name: COLUMN agent_skill_runs.conversation_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_runs.conversation_id IS '会话 ID（试运行为空）';


--
-- Name: COLUMN agent_skill_runs.trigger; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_runs.trigger IS '触发方式：slash / model / test';


--
-- Name: COLUMN agent_skill_runs.status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_runs.status IS '结果：ok / insufficient_data / invalid_args / failed';


--
-- Name: COLUMN agent_skill_runs.error_code; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_runs.error_code IS '失败错误码';


--
-- Name: COLUMN agent_skill_runs.error_message; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_runs.error_message IS '失败信息';


--
-- Name: COLUMN agent_skill_runs.args; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_runs.args IS '归一化后的参数';


--
-- Name: COLUMN agent_skill_runs.parse; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_runs.parse IS '参数解析元信息（strategy/model/prompt_version/elapsed_ms/warnings）';


--
-- Name: COLUMN agent_skill_runs.sample_size; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_runs.sample_size IS '样本条数';


--
-- Name: COLUMN agent_skill_runs.duration_ms; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_runs.duration_ms IS '执行耗时 ms';


--
-- Name: COLUMN agent_skill_runs.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_runs.created_at IS '创建时间';


--
-- Name: agent_skill_runs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.agent_skill_runs ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.agent_skill_runs_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: agent_skill_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_skill_versions (
    id integer NOT NULL,
    skill_id integer NOT NULL,
    version_no integer NOT NULL,
    definition jsonb NOT NULL,
    definition_hash character varying(64) DEFAULT ''::character varying NOT NULL,
    validation jsonb,
    created_by integer,
    published_at timestamp without time zone,
    created_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE agent_skill_versions; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.agent_skill_versions IS 'AI 技能版本（平台声明式 DSL / 用户提示词 / 代码技能元信息）';


--
-- Name: COLUMN agent_skill_versions.skill_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_versions.skill_id IS '技能 FK，删除技能时级联删除';


--
-- Name: COLUMN agent_skill_versions.version_no; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_versions.version_no IS '版本号，从 1 递增';


--
-- Name: COLUMN agent_skill_versions.definition; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_versions.definition IS '定义 JSON（平台声明式 DSL、用户提示词或代码技能元信息）';


--
-- Name: COLUMN agent_skill_versions.definition_hash; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_versions.definition_hash IS '定义 SHA-256，便于审计';


--
-- Name: COLUMN agent_skill_versions.validation; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_versions.validation IS '最近一次校验结果（errors/warnings）';


--
-- Name: COLUMN agent_skill_versions.created_by; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_versions.created_by IS '创建人 user_id';


--
-- Name: COLUMN agent_skill_versions.published_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_versions.published_at IS '发布时间；NULL 表示草稿';


--
-- Name: COLUMN agent_skill_versions.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skill_versions.created_at IS '创建时间';


--
-- Name: agent_skill_versions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.agent_skill_versions ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.agent_skill_versions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: agent_skills; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.agent_skills (
    id integer NOT NULL,
    scope character varying(16) NOT NULL,
    owner_user_id integer,
    skill_key character varying(48) NOT NULL,
    name character varying(48) NOT NULL,
    description character varying(200) DEFAULT ''::character varying NOT NULL,
    kind character varying(16) DEFAULT 'prompt'::character varying NOT NULL,
    category character varying(16) DEFAULT 'custom'::character varying NOT NULL,
    status character varying(16) DEFAULT 'draft'::character varying NOT NULL,
    slash_alias character varying(24),
    current_version_no integer,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_agent_skills_scope CHECK (((scope)::text = ANY (ARRAY[('system'::character varying)::text, ('user'::character varying)::text]))),
    CONSTRAINT ck_agent_skills_scope_kind CHECK (((((scope)::text = 'system'::text) AND ((kind)::text = ANY (ARRAY[('code'::character varying)::text, ('declarative'::character varying)::text, ('prompt'::character varying)::text]))) OR (((scope)::text = 'user'::text) AND ((kind)::text = 'prompt'::text)))),
    CONSTRAINT ck_agent_skills_status CHECK (((status)::text = ANY (ARRAY[('draft'::character varying)::text, ('active'::character varying)::text, ('disabled'::character varying)::text, ('archived'::character varying)::text])))
);


--
-- Name: TABLE agent_skills; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.agent_skills IS 'AI 技能（平台 code/declarative/prompt + 用户私有提示词技能）';


--
-- Name: COLUMN agent_skills.scope; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skills.scope IS '归属：system / user';


--
-- Name: COLUMN agent_skills.owner_user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skills.owner_user_id IS '用户技能归属；系统技能为空';


--
-- Name: COLUMN agent_skills.skill_key; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skills.skill_key IS '稳定键，工具名为 skill_<key>';


--
-- Name: COLUMN agent_skills.name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skills.name IS '技能显示名';


--
-- Name: COLUMN agent_skills.description; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skills.description IS '能力描述，供模型选择与页面展示';


--
-- Name: COLUMN agent_skills.kind; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skills.kind IS '实现类型：system 为 code/declarative/prompt，user 为 prompt';


--
-- Name: COLUMN agent_skills.category; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skills.category IS '分类：body / swim / fitness / dance / profile / custom';


--
-- Name: COLUMN agent_skills.status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skills.status IS '状态：draft / active / disabled / archived';


--
-- Name: COLUMN agent_skills.slash_alias; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skills.slash_alias IS '斜杠别名（可空，如 体脂腰围）';


--
-- Name: COLUMN agent_skills.current_version_no; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skills.current_version_no IS '当前发布版本号；未发布为空';


--
-- Name: COLUMN agent_skills.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skills.created_at IS '创建时间';


--
-- Name: COLUMN agent_skills.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.agent_skills.updated_at IS '更新时间';


--
-- Name: agent_skills_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.agent_skills ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.agent_skills_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: ai_feature_routes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_feature_routes (
    id integer NOT NULL,
    feature_key character varying(64) NOT NULL,
    model_alias character varying(64) NOT NULL,
    timeout_seconds numeric(6,1),
    params_override jsonb DEFAULT '{}'::jsonb NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    remark character varying(200) DEFAULT ''::character varying NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_ai_feature_routes_timeout CHECK (((timeout_seconds IS NULL) OR (timeout_seconds > (0)::numeric)))
);


--
-- Name: TABLE ai_feature_routes; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.ai_feature_routes IS 'AI 功能路由（一个功能点配一个模型别名，单模型不降级）';


--
-- Name: COLUMN ai_feature_routes.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_feature_routes.id IS '主键';


--
-- Name: COLUMN ai_feature_routes.feature_key; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_feature_routes.feature_key IS '功能键（唯一），取值由代码常量固定：agent.chat / agent.skill_parse / import.text / import.vision / report.weekly / report.monthly / advice.daily';


--
-- Name: COLUMN ai_feature_routes.model_alias; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_feature_routes.model_alias IS '目标模型别名（逻辑关联 ai_models.alias，保存时由应用校验存在且启用）';


--
-- Name: COLUMN ai_feature_routes.timeout_seconds; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_feature_routes.timeout_seconds IS '该功能点的读超时（秒，可空；空则依次用模型、来源默认）';


--
-- Name: COLUMN ai_feature_routes.params_override; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_feature_routes.params_override IS '覆盖模型 params / extra_body 的 JSON（如报告关思考写 extra_body.enable_thinking=false）';


--
-- Name: COLUMN ai_feature_routes.enabled; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_feature_routes.enabled IS '是否启用；停用后该功能视为未配置，解析直接报错';


--
-- Name: COLUMN ai_feature_routes.remark; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_feature_routes.remark IS '备注（该功能点选型原因等）';


--
-- Name: COLUMN ai_feature_routes.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_feature_routes.created_at IS '创建时间';


--
-- Name: COLUMN ai_feature_routes.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_feature_routes.updated_at IS '更新时间（保存即生效的版本判断依据）';


--
-- Name: ai_feature_routes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.ai_feature_routes ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.ai_feature_routes_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: ai_models; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_models (
    id integer NOT NULL,
    alias character varying(64) NOT NULL,
    provider_id integer NOT NULL,
    upstream_name character varying(128) NOT NULL,
    supports_text boolean DEFAULT true NOT NULL,
    supports_vision boolean DEFAULT false NOT NULL,
    supports_tools boolean DEFAULT false NOT NULL,
    supports_structured_output boolean DEFAULT true NOT NULL,
    structured_method character varying(24) DEFAULT 'json_schema'::character varying NOT NULL,
    timeout_seconds numeric(6,1),
    extra_body jsonb DEFAULT '{}'::jsonb NOT NULL,
    params jsonb DEFAULT '{}'::jsonb NOT NULL,
    selectable_for_chat boolean DEFAULT true NOT NULL,
    status character varying(16) DEFAULT 'active'::character varying NOT NULL,
    sort_order integer DEFAULT 0 NOT NULL,
    remark character varying(200) DEFAULT ''::character varying NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    supports_embedding boolean DEFAULT false NOT NULL,
    CONSTRAINT ck_ai_models_method CHECK (((structured_method)::text = ANY (ARRAY[('json_schema'::character varying)::text, ('function_calling'::character varying)::text, ('json_mode'::character varying)::text]))),
    CONSTRAINT ck_ai_models_status CHECK (((status)::text = ANY (ARRAY[('active'::character varying)::text, ('disabled'::character varying)::text]))),
    CONSTRAINT ck_ai_models_timeout CHECK (((timeout_seconds IS NULL) OR (timeout_seconds > (0)::numeric)))
);


--
-- Name: TABLE ai_models; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.ai_models IS 'AI 模型清单（业务别名 + 来源 + 上游模型名 + 能力声明）';


--
-- Name: COLUMN ai_models.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.id IS '主键';


--
-- Name: COLUMN ai_models.alias; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.alias IS '业务别名（唯一）；代码、会话、报告与前端下拉只认别名';


--
-- Name: COLUMN ai_models.provider_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.provider_id IS '所属来源 FK → ai_providers.id，RESTRICT（先解绑才能删来源）';


--
-- Name: COLUMN ai_models.upstream_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.upstream_name IS '上游模型名（真正发给服务商的 model 字段），可与别名不同';


--
-- Name: COLUMN ai_models.supports_text; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.supports_text IS '是否支持纯文本对话';


--
-- Name: COLUMN ai_models.supports_vision; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.supports_vision IS '是否支持图片输入（图片以 data URL 传入）';


--
-- Name: COLUMN ai_models.supports_tools; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.supports_tools IS '是否支持工具调用；agent.chat 路由必须为 true';


--
-- Name: COLUMN ai_models.supports_structured_output; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.supports_structured_output IS '是否支持结构化输出；导入/报告/建议/技能解析路由必须为 true';


--
-- Name: COLUMN ai_models.structured_method; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.structured_method IS '结构化输出方式：json_schema / function_calling / json_mode';


--
-- Name: COLUMN ai_models.timeout_seconds; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.timeout_seconds IS '模型级读超时（秒，可空；空则用来源默认）';


--
-- Name: COLUMN ai_models.extra_body; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.extra_body IS '附加请求体 JSON（如 {"enable_thinking": false}）；与路由 params_override 合并';


--
-- Name: COLUMN ai_models.params; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.params IS '通用参数 JSON（如 temperature / max_tokens）；路由可覆盖';


--
-- Name: COLUMN ai_models.selectable_for_chat; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.selectable_for_chat IS '是否出现在 AI 助手页的模型下拉';


--
-- Name: COLUMN ai_models.status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.status IS '状态：active / disabled；停用后路由不可引用';


--
-- Name: COLUMN ai_models.sort_order; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.sort_order IS '下拉与列表排序';


--
-- Name: COLUMN ai_models.remark; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.remark IS '备注（实测结论、能力限制等人工说明）';


--
-- Name: COLUMN ai_models.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.created_at IS '创建时间';


--
-- Name: COLUMN ai_models.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.updated_at IS '更新时间（保存即生效的版本判断依据）';


--
-- Name: COLUMN ai_models.supports_embedding; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_models.supports_embedding IS '向量化能力：调用来源的 /embeddings，供随记语义检索使用';


--
-- Name: ai_models_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.ai_models ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.ai_models_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: ai_providers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_providers (
    id integer NOT NULL,
    provider_key character varying(48) NOT NULL,
    name character varying(64) NOT NULL,
    base_url character varying(255) NOT NULL,
    api_key_env character varying(64) DEFAULT ''::character varying NOT NULL,
    api_key_cipher text,
    timeout_seconds numeric(6,1) DEFAULT 30.0 NOT NULL,
    max_retries integer DEFAULT 1 NOT NULL,
    extra_headers jsonb DEFAULT '{}'::jsonb NOT NULL,
    status character varying(16) DEFAULT 'active'::character varying NOT NULL,
    remark character varying(200) DEFAULT ''::character varying NOT NULL,
    updated_by integer,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_ai_providers_retries CHECK (((max_retries >= 0) AND (max_retries <= 5))),
    CONSTRAINT ck_ai_providers_status CHECK (((status)::text = ANY (ARRAY[('active'::character varying)::text, ('disabled'::character varying)::text]))),
    CONSTRAINT ck_ai_providers_timeout CHECK ((timeout_seconds > (0)::numeric))
);


--
-- Name: TABLE ai_providers; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.ai_providers IS 'AI 模型来源（一个 base_url + 一套凭据；可多来源供不同功能点分别使用）';


--
-- Name: COLUMN ai_providers.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_providers.id IS '主键';


--
-- Name: COLUMN ai_providers.provider_key; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_providers.provider_key IS '来源短标识（唯一，如 maas-default），供审计与排查引用';


--
-- Name: COLUMN ai_providers.name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_providers.name IS '来源显示名';


--
-- Name: COLUMN ai_providers.base_url; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_providers.base_url IS 'OpenAI 兼容接口地址（含 /v1 之类的兼容路径，不含密钥）';


--
-- Name: COLUMN ai_providers.api_key_env; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_providers.api_key_env IS '可选：密钥所在进程环境变量名；优先使用 api_key_cipher';


--
-- Name: COLUMN ai_providers.api_key_cipher; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_providers.api_key_cipher IS '管理页写入的加密密钥（SECRET_KEY 派生密钥加密）；优先使用，空时才读 api_key_env';


--
-- Name: COLUMN ai_providers.timeout_seconds; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_providers.timeout_seconds IS '来源默认读超时（秒）；模型与调用点可覆盖';


--
-- Name: COLUMN ai_providers.max_retries; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_providers.max_retries IS '来源默认重试次数（0~5）';


--
-- Name: COLUMN ai_providers.extra_headers; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_providers.extra_headers IS '附加请求头 JSON（如自定义鉴权头，不含密钥）';


--
-- Name: COLUMN ai_providers.status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_providers.status IS '状态：active / disabled；停用后不参与解析';


--
-- Name: COLUMN ai_providers.remark; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_providers.remark IS '备注（额度、计费口径等人工说明）';


--
-- Name: COLUMN ai_providers.updated_by; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_providers.updated_by IS '最近维护人 user_id（逻辑外键）';


--
-- Name: COLUMN ai_providers.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_providers.created_at IS '创建时间';


--
-- Name: COLUMN ai_providers.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.ai_providers.updated_at IS '更新时间（保存即生效的版本判断依据）';


--
-- Name: ai_providers_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.ai_providers ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.ai_providers_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: body_basic_goal; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.body_basic_goal (
    target_weight_kg numeric(10,2),
    target_body_fat_pct numeric(6,2),
    id integer NOT NULL,
    user_id integer NOT NULL,
    record_date date NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE body_basic_goal; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.body_basic_goal IS '身材期望指标（目标体重/目标体脂率）';


--
-- Name: COLUMN body_basic_goal.target_weight_kg; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_basic_goal.target_weight_kg IS '目标体重';


--
-- Name: COLUMN body_basic_goal.target_body_fat_pct; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_basic_goal.target_body_fat_pct IS '目标体脂率 %';


--
-- Name: COLUMN body_basic_goal.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_basic_goal.id IS '主键';


--
-- Name: COLUMN body_basic_goal.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_basic_goal.user_id IS '用户（逻辑外键，归属校验在应用层）';


--
-- Name: COLUMN body_basic_goal.record_date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_basic_goal.record_date IS '记录日期（一日一行）';


--
-- Name: COLUMN body_basic_goal.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_basic_goal.created_at IS '创建时间';


--
-- Name: COLUMN body_basic_goal.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_basic_goal.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: body_basic_records; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.body_basic_records (
    height_cm numeric(6,2),
    weight_kg numeric(10,2),
    body_fat_pct numeric(6,2),
    id integer NOT NULL,
    user_id integer NOT NULL,
    record_date date NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE body_basic_records; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.body_basic_records IS '身材基础记录（身高/体重/体脂率）';


--
-- Name: COLUMN body_basic_records.height_cm; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_basic_records.height_cm IS '身高';


--
-- Name: COLUMN body_basic_records.weight_kg; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_basic_records.weight_kg IS '体重';


--
-- Name: COLUMN body_basic_records.body_fat_pct; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_basic_records.body_fat_pct IS '体脂率 %';


--
-- Name: COLUMN body_basic_records.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_basic_records.id IS '主键';


--
-- Name: COLUMN body_basic_records.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_basic_records.user_id IS '用户（逻辑外键，归属校验在应用层）';


--
-- Name: COLUMN body_basic_records.record_date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_basic_records.record_date IS '记录日期（一日一行）';


--
-- Name: COLUMN body_basic_records.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_basic_records.created_at IS '创建时间';


--
-- Name: COLUMN body_basic_records.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_basic_records.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: body_basic_records_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.body_basic_records_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: body_basic_records_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.body_basic_records_id_seq OWNED BY public.body_basic_records.id;


--
-- Name: body_dimensions_goal; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.body_dimensions_goal (
    target_arm_circ_cm numeric(6,2),
    target_chest_circ_cm numeric(6,2),
    target_waist_circ_cm numeric(6,2),
    target_hip_circ_cm numeric(6,2),
    target_thigh_circ_cm numeric(6,2),
    target_calf_circ_cm numeric(6,2),
    id integer NOT NULL,
    user_id integer NOT NULL,
    record_date date NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE body_dimensions_goal; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.body_dimensions_goal IS '身材目标围度（目标臂/胸/腰/臀/大腿/小腿围）';


--
-- Name: COLUMN body_dimensions_goal.target_arm_circ_cm; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_goal.target_arm_circ_cm IS '目标臂围';


--
-- Name: COLUMN body_dimensions_goal.target_chest_circ_cm; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_goal.target_chest_circ_cm IS '目标胸围';


--
-- Name: COLUMN body_dimensions_goal.target_waist_circ_cm; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_goal.target_waist_circ_cm IS '目标腰围';


--
-- Name: COLUMN body_dimensions_goal.target_hip_circ_cm; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_goal.target_hip_circ_cm IS '目标臀围';


--
-- Name: COLUMN body_dimensions_goal.target_thigh_circ_cm; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_goal.target_thigh_circ_cm IS '目标大腿围';


--
-- Name: COLUMN body_dimensions_goal.target_calf_circ_cm; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_goal.target_calf_circ_cm IS '目标小腿围';


--
-- Name: COLUMN body_dimensions_goal.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_goal.id IS '主键';


--
-- Name: COLUMN body_dimensions_goal.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_goal.user_id IS '用户（逻辑外键，归属校验在应用层）';


--
-- Name: COLUMN body_dimensions_goal.record_date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_goal.record_date IS '记录日期（一日一行）';


--
-- Name: COLUMN body_dimensions_goal.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_goal.created_at IS '创建时间';


--
-- Name: COLUMN body_dimensions_goal.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_goal.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: body_dimensions_records; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.body_dimensions_records (
    neck_cm numeric(6,2),
    shoulder_width_cm numeric(6,2),
    arm_circ_cm numeric(6,2),
    chest_circ_cm numeric(6,2),
    waist_circ_cm numeric(6,2),
    hip_circ_cm numeric(6,2),
    thigh_circ_cm numeric(6,2),
    calf_circ_cm numeric(6,2),
    id integer NOT NULL,
    user_id integer NOT NULL,
    record_date date NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE body_dimensions_records; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.body_dimensions_records IS '身材围度记录（颈/肩/臂/胸/腰/臀/大腿/小腿围）';


--
-- Name: COLUMN body_dimensions_records.neck_cm; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_records.neck_cm IS '颈围';


--
-- Name: COLUMN body_dimensions_records.shoulder_width_cm; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_records.shoulder_width_cm IS '肩宽';


--
-- Name: COLUMN body_dimensions_records.arm_circ_cm; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_records.arm_circ_cm IS '臂围';


--
-- Name: COLUMN body_dimensions_records.chest_circ_cm; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_records.chest_circ_cm IS '胸围';


--
-- Name: COLUMN body_dimensions_records.waist_circ_cm; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_records.waist_circ_cm IS '腰围';


--
-- Name: COLUMN body_dimensions_records.hip_circ_cm; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_records.hip_circ_cm IS '臀围';


--
-- Name: COLUMN body_dimensions_records.thigh_circ_cm; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_records.thigh_circ_cm IS '大腿围';


--
-- Name: COLUMN body_dimensions_records.calf_circ_cm; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_records.calf_circ_cm IS '小腿围';


--
-- Name: COLUMN body_dimensions_records.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_records.id IS '主键';


--
-- Name: COLUMN body_dimensions_records.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_records.user_id IS '用户（逻辑外键，归属校验在应用层）';


--
-- Name: COLUMN body_dimensions_records.record_date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_records.record_date IS '记录日期（一日一行）';


--
-- Name: COLUMN body_dimensions_records.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_records.created_at IS '创建时间';


--
-- Name: COLUMN body_dimensions_records.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.body_dimensions_records.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: body_girth_records_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.body_girth_records_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: body_girth_records_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.body_girth_records_id_seq OWNED BY public.body_dimensions_records.id;


--
-- Name: body_goal_records_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.body_goal_records_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: body_goal_records_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.body_goal_records_id_seq OWNED BY public.body_basic_goal.id;


--
-- Name: body_target_records_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.body_target_records_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: body_target_records_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.body_target_records_id_seq OWNED BY public.body_dimensions_goal.id;


--
-- Name: daily_advice; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.daily_advice (
    id integer NOT NULL,
    user_id integer NOT NULL,
    advice_date date NOT NULL,
    status character varying(16) DEFAULT 'generating'::character varying NOT NULL,
    mode character varying(16) DEFAULT 'ai'::character varying NOT NULL,
    verdict character varying(64),
    focus character varying(120),
    intensity character varying(64),
    body_parts jsonb,
    text character varying(200),
    facts jsonb NOT NULL,
    data_hash character varying(64) DEFAULT ''::character varying NOT NULL,
    model_name character varying(64),
    prompt_version character varying(48),
    generation_ms integer DEFAULT 0 NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    error_code character varying(48),
    error_message character varying(500),
    generated_at timestamp without time zone,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_daily_advice_mode CHECK (((mode)::text = ANY (ARRAY[('ai'::character varying)::text, ('rule'::character varying)::text]))),
    CONSTRAINT ck_daily_advice_status CHECK (((status)::text = ANY (ARRAY[('generating'::character varying)::text, ('ready'::character varying)::text, ('failed'::character varying)::text])))
);


--
-- Name: TABLE daily_advice; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.daily_advice IS '每日训练建议（侧栏常驻；一天一条，事实快照 + 五段自然表达）';


--
-- Name: COLUMN daily_advice.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.id IS '主键';


--
-- Name: COLUMN daily_advice.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.user_id IS '用户 FK，删除账号时级联删除';


--
-- Name: COLUMN daily_advice.advice_date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.advice_date IS '建议所属日（一天一条）';


--
-- Name: COLUMN daily_advice.status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.status IS '状态：generating / ready / failed';


--
-- Name: COLUMN daily_advice.mode; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.mode IS '生成方式：ai（模型生成）/ rule（无数据规则文案，不调模型）';


--
-- Name: COLUMN daily_advice.verdict; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.verdict IS '今日结论（自由文本，前缀为 适合 / 适合但收敛 / 克制 / 休息，决定标签配色）';


--
-- Name: COLUMN daily_advice.focus; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.focus IS '训练安排（自由文本：动作方向、部位与避让，不限于有氧/无氧）';


--
-- Name: COLUMN daily_advice.intensity; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.intensity IS '建议强度（自由文本，前缀为 很低 / 低 / 中 / 高 / 很高，后接 RPE/时长口径）';


--
-- Name: COLUMN daily_advice.body_parts; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.body_parts IS '建议的健身部位数组（最多 2 个）';


--
-- Name: COLUMN daily_advice.text; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.text IS '侧栏五句正文（判断/训练/播报/提示/鼓励，≤170 字）';


--
-- Name: COLUMN daily_advice.facts; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.facts IS '生成时的事实快照（确定性计算，含硬约束）';


--
-- Name: COLUMN daily_advice.data_hash; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.data_hash IS 'facts 的 SHA-256，用于同日重算判断';


--
-- Name: COLUMN daily_advice.model_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.model_name IS '生成所用模型';


--
-- Name: COLUMN daily_advice.prompt_version; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.prompt_version IS '提示词版本 ID（如 daily_advice.v5）';


--
-- Name: COLUMN daily_advice.generation_ms; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.generation_ms IS '模型耗时 ms';


--
-- Name: COLUMN daily_advice.attempts; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.attempts IS '当天尝试次数（失败重试上限用）';


--
-- Name: COLUMN daily_advice.error_code; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.error_code IS '失败错误码';


--
-- Name: COLUMN daily_advice.error_message; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.error_message IS '失败信息';


--
-- Name: COLUMN daily_advice.generated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.generated_at IS '生成完成时间';


--
-- Name: COLUMN daily_advice.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.created_at IS '创建时间';


--
-- Name: COLUMN daily_advice.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.daily_advice.updated_at IS '更新时间（ORM onupdate 自动刷新；也用于判断 generating 是否卡死）';


--
-- Name: daily_advice_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.daily_advice ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.daily_advice_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: dance_notes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.dance_notes (
    id integer NOT NULL,
    dance_id integer NOT NULL,
    rating smallint,
    video_effect smallint,
    notes text
);


--
-- Name: TABLE dance_notes; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.dance_notes IS '舞蹈练后心得（一条舞蹈记录 1:1）';


--
-- Name: COLUMN dance_notes.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_notes.id IS '主键';


--
-- Name: COLUMN dance_notes.dance_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_notes.dance_id IS '所属舞蹈记录 FK，唯一（CASCADE）';


--
-- Name: COLUMN dance_notes.rating; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_notes.rating IS '自我评估星级 1~5';


--
-- Name: COLUMN dance_notes.video_effect; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_notes.video_effect IS '视频效果星级 1~5';


--
-- Name: COLUMN dance_notes.notes; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_notes.notes IS '感悟';


--
-- Name: dance_notes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.dance_notes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: dance_notes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.dance_notes_id_seq OWNED BY public.dance_notes.id;


--
-- Name: dance_records; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.dance_records (
    id integer NOT NULL,
    user_id integer NOT NULL,
    date date NOT NULL,
    dance_type character varying(32),
    stars smallint,
    style character varying(64),
    duration_s integer,
    avg_heart_rate integer,
    max_heart_rate integer,
    calories numeric(8,2),
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    status character varying(16) DEFAULT 'recorded'::character varying NOT NULL,
    remark character varying(255),
    start_time timestamp without time zone,
    end_time timestamp without time zone,
    teacher character varying(64),
    CONSTRAINT ck_dance_records_status CHECK (((status)::text = ANY (ARRAY[('planned'::character varying)::text, ('recorded'::character varying)::text])))
);


--
-- Name: TABLE dance_records; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.dance_records IS '舞蹈记录/计划（含课程起止时间；2026-11 支持计划态）';


--
-- Name: COLUMN dance_records.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_records.id IS '主键';


--
-- Name: COLUMN dance_records.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_records.user_id IS '用户（逻辑外键，归属校验在应用层）';


--
-- Name: COLUMN dance_records.date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_records.date IS '记录日期';


--
-- Name: COLUMN dance_records.dance_type; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_records.dance_type IS '舞种（可自由输入，计划/记录态必填，接口校验）';


--
-- Name: COLUMN dance_records.stars; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_records.stars IS '完成度星级 1~5（计划/记录态必填，接口校验）';


--
-- Name: COLUMN dance_records.style; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_records.style IS '舞蹈风格自由文本';


--
-- Name: COLUMN dance_records.duration_s; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_records.duration_s IS '时长（秒，两态可空；可由 start_time/end_time 推导）';


--
-- Name: COLUMN dance_records.avg_heart_rate; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_records.avg_heart_rate IS '平均心率';


--
-- Name: COLUMN dance_records.max_heart_rate; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_records.max_heart_rate IS '最高心率';


--
-- Name: COLUMN dance_records.calories; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_records.calories IS '消耗 kcal';


--
-- Name: COLUMN dance_records.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_records.created_at IS '创建时间';


--
-- Name: COLUMN dance_records.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_records.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: COLUMN dance_records.status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_records.status IS 'planned|recorded（两态均需舞种和星级）';


--
-- Name: COLUMN dance_records.remark; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_records.remark IS '备注（计划/记录均可填）';


--
-- Name: COLUMN dance_records.start_time; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_records.start_time IS '课程开始时间（含日期与时分）';


--
-- Name: COLUMN dance_records.end_time; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_records.end_time IS '课程结束时间';


--
-- Name: COLUMN dance_records.teacher; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.dance_records.teacher IS '舞蹈老师';


--
-- Name: dance_records_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.dance_records_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: dance_records_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.dance_records_id_seq OWNED BY public.dance_records.id;


--
-- Name: diet_food_aliases; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.diet_food_aliases (
    id integer NOT NULL,
    food_id integer NOT NULL,
    alias character varying(160) NOT NULL,
    alias_norm character varying(160) NOT NULL,
    alias_type character varying(16) DEFAULT 'common'::character varying NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_diet_food_aliases_type CHECK (((alias_type)::text = ANY ((ARRAY['english'::character varying, 'pinyin'::character varying, 'initials'::character varying, 'common'::character varying])::text[])))
);


--
-- Name: TABLE diet_food_aliases; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.diet_food_aliases IS '饮食食物别名（英文名 / 全拼 / 首字母 / 俗称），用于搜索命中';


--
-- Name: COLUMN diet_food_aliases.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_food_aliases.id IS '主键';


--
-- Name: COLUMN diet_food_aliases.food_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_food_aliases.food_id IS '所属食物 FK，删除食物时级联删除';


--
-- Name: COLUMN diet_food_aliases.alias; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_food_aliases.alias IS '别名原文';


--
-- Name: COLUMN diet_food_aliases.alias_norm; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_food_aliases.alias_norm IS '规范化别名（NFKC、小写、去空白）';


--
-- Name: COLUMN diet_food_aliases.alias_type; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_food_aliases.alias_type IS '别名类型：english 英文名 / pinyin 全拼 / initials 拼音首字母 / common 俗称';


--
-- Name: COLUMN diet_food_aliases.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_food_aliases.created_at IS '创建时间';


--
-- Name: diet_food_aliases_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.diet_food_aliases ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.diet_food_aliases_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: diet_food_portions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.diet_food_portions (
    id integer NOT NULL,
    food_id integer NOT NULL,
    unit_name character varying(32) NOT NULL,
    grams numeric(10,1) NOT NULL,
    sort_order integer DEFAULT 0 NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_diet_food_portions_grams CHECK ((grams > (0)::numeric))
);


--
-- Name: TABLE diet_food_portions; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.diet_food_portions IS '饮食食物常用份量（如 1 碗 = 150g），录入时一键选中';


--
-- Name: COLUMN diet_food_portions.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_food_portions.id IS '主键';


--
-- Name: COLUMN diet_food_portions.food_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_food_portions.food_id IS '所属食物 FK，删除食物时级联删除';


--
-- Name: COLUMN diet_food_portions.unit_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_food_portions.unit_name IS '份量名称（如 1 碗 / 1 个 / 1 盒）';


--
-- Name: COLUMN diet_food_portions.grams; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_food_portions.grams IS '该份量对应的可食部克数';


--
-- Name: COLUMN diet_food_portions.sort_order; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_food_portions.sort_order IS '展示顺序，升序';


--
-- Name: COLUMN diet_food_portions.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_food_portions.created_at IS '创建时间';


--
-- Name: diet_food_portions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.diet_food_portions ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.diet_food_portions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: diet_foods_library; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.diet_foods_library (
    id integer NOT NULL,
    owner_user_id integer,
    food_code character varying(32),
    name character varying(120) NOT NULL,
    name_norm character varying(120) NOT NULL,
    english_name character varying(255) DEFAULT ''::character varying NOT NULL,
    category_l1 character varying(64) DEFAULT ''::character varying NOT NULL,
    category_l2 character varying(64) DEFAULT ''::character varying NOT NULL,
    edible_pct numeric(8,2),
    energy_kcal numeric(10,2),
    energy_kj numeric(10,2),
    protein_g numeric(10,2),
    fat_g numeric(10,2),
    carb_g numeric(10,2),
    fiber_g numeric(10,2),
    sodium_mg numeric(10,2),
    gi numeric(8,2),
    extra_nutrients jsonb DEFAULT '{}'::jsonb NOT NULL,
    raw_values jsonb DEFAULT '{}'::jsonb NOT NULL,
    source character varying(32) DEFAULT 'custom'::character varying NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_diet_foods_library_energy CHECK (((energy_kcal IS NULL) OR (energy_kcal >= (0)::numeric))),
    CONSTRAINT ck_diet_foods_library_macros CHECK ((((protein_g IS NULL) OR (protein_g >= (0)::numeric)) AND ((fat_g IS NULL) OR (fat_g >= (0)::numeric)) AND ((carb_g IS NULL) OR (carb_g >= (0)::numeric)))),
    CONSTRAINT ck_diet_foods_library_owner_source CHECK (((owner_user_id IS NULL) OR ((source)::text = 'custom'::text))),
    CONSTRAINT ck_diet_foods_library_source CHECK (((source)::text = ANY ((ARRAY['cn_food_composition_v6'::character varying, 'cn_food_composition_cdc'::character varying, 'jp_mext_2020'::character varying, 'usda_fdc'::character varying, 'hk_cfs'::character varying, 'custom'::character varying])::text[])))
);


--
-- Name: TABLE diet_foods_library; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.diet_foods_library IS '饮食食物库（owner_user_id 为空 = 系统食物，非空 = 用户自定义食物）';


--
-- Name: COLUMN diet_foods_library.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.id IS '主键';


--
-- Name: COLUMN diet_foods_library.owner_user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.owner_user_id IS '自定义食物归属用户 FK；NULL 表示系统食物（全用户可见只读）';


--
-- Name: COLUMN diet_foods_library.food_code; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.food_code IS '系统食物来源编码（《中国食物成分表》foodCode），自定义食物为空';


--
-- Name: COLUMN diet_foods_library.name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.name IS '食物名称';


--
-- Name: COLUMN diet_foods_library.name_norm; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.name_norm IS '规范化名称：NFKC、小写、去空白，用于等值/子串检索';


--
-- Name: COLUMN diet_foods_library.english_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.english_name IS '英文名，可空';


--
-- Name: COLUMN diet_foods_library.category_l1; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.category_l1 IS '一级分类（大类）';


--
-- Name: COLUMN diet_foods_library.category_l2; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.category_l2 IS '二级分类（小类）';


--
-- Name: COLUMN diet_foods_library.edible_pct; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.edible_pct IS '可食部百分比（%）';


--
-- Name: COLUMN diet_foods_library.energy_kcal; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.energy_kcal IS '每 100g 可食部热量（kcal）';


--
-- Name: COLUMN diet_foods_library.energy_kj; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.energy_kj IS '每 100g 可食部能量（kJ）';


--
-- Name: COLUMN diet_foods_library.protein_g; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.protein_g IS '每 100g 可食部蛋白质（g）';


--
-- Name: COLUMN diet_foods_library.fat_g; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.fat_g IS '每 100g 可食部脂肪（g）';


--
-- Name: COLUMN diet_foods_library.carb_g; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.carb_g IS '每 100g 可食部碳水化合物（g）';


--
-- Name: COLUMN diet_foods_library.fiber_g; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.fiber_g IS '每 100g 可食部膳食纤维（g），可空';


--
-- Name: COLUMN diet_foods_library.sodium_mg; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.sodium_mg IS '每 100g 可食部钠（mg），可空';


--
-- Name: COLUMN diet_foods_library.gi; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.gi IS '升糖指数 GI，可空';


--
-- Name: COLUMN diet_foods_library.extra_nutrients; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.extra_nutrients IS '其余营养成分 jsonb（水分/胆固醇/维生素/矿物质等，键为源字段名）';


--
-- Name: COLUMN diet_foods_library.raw_values; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.raw_values IS '核心字段原始文本 jsonb（保留 Tr、— 等原值）';


--
-- Name: COLUMN diet_foods_library.source; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.source IS '来源：cn_food_composition_v6 中国食物成分表第6版 / cn_food_composition_cdc 中国疾控中心食物营养成分查询平台 / jp_mext_2020 日本文部科学省食品标准成分表 / usda_fdc USDA FoodData Central / hk_cfs 香港食物安全中心 / custom 用户自定义';


--
-- Name: COLUMN diet_foods_library.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.created_at IS '创建时间';


--
-- Name: COLUMN diet_foods_library.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_foods_library.updated_at IS '更新时间';


--
-- Name: diet_foods_library_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.diet_foods_library ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.diet_foods_library_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: diet_goals; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.diet_goals (
    user_id integer NOT NULL,
    mode character varying(8) DEFAULT 'auto'::character varying NOT NULL,
    activity_level character varying(16) DEFAULT 'light'::character varying NOT NULL,
    goal_type character varying(16) DEFAULT 'maintain'::character varying NOT NULL,
    target_kcal numeric(10,1),
    protein_g numeric(10,1),
    fat_g numeric(10,1),
    carb_g numeric(10,1),
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_diet_goals_activity CHECK (((activity_level)::text = ANY ((ARRAY['sedentary'::character varying, 'light'::character varying, 'moderate'::character varying, 'active'::character varying, 'very_active'::character varying])::text[]))),
    CONSTRAINT ck_diet_goals_manual CHECK ((((mode)::text = 'auto'::text) OR ((target_kcal IS NOT NULL) AND (protein_g IS NOT NULL) AND (fat_g IS NOT NULL) AND (carb_g IS NOT NULL)))),
    CONSTRAINT ck_diet_goals_mode CHECK (((mode)::text = ANY ((ARRAY['auto'::character varying, 'manual'::character varying])::text[]))),
    CONSTRAINT ck_diet_goals_type CHECK (((goal_type)::text = ANY ((ARRAY['lose'::character varying, 'maintain'::character varying, 'gain'::character varying])::text[])))
);


--
-- Name: TABLE diet_goals; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.diet_goals IS '饮食每日目标（自动推荐基于性别/年龄/身高/体重实时计算，手动模式保存覆盖值）';


--
-- Name: COLUMN diet_goals.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_goals.user_id IS '用户 PK / FK，删除账号时级联删除';


--
-- Name: COLUMN diet_goals.mode; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_goals.mode IS '目标模式：auto 自动推荐 / manual 手动设置';


--
-- Name: COLUMN diet_goals.activity_level; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_goals.activity_level IS '活动水平：sedentary 久坐 / light 轻度 / moderate 中度 / active 较高 / very_active 很高';


--
-- Name: COLUMN diet_goals.goal_type; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_goals.goal_type IS '目标类型：lose 减脂 / maintain 保持 / gain 增重';


--
-- Name: COLUMN diet_goals.target_kcal; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_goals.target_kcal IS '手动模式每日目标热量（kcal），自动模式为空';


--
-- Name: COLUMN diet_goals.protein_g; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_goals.protein_g IS '手动模式每日目标蛋白质（g），自动模式为空';


--
-- Name: COLUMN diet_goals.fat_g; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_goals.fat_g IS '手动模式每日目标脂肪（g），自动模式为空';


--
-- Name: COLUMN diet_goals.carb_g; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_goals.carb_g IS '手动模式每日目标碳水（g），自动模式为空';


--
-- Name: COLUMN diet_goals.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_goals.created_at IS '创建时间';


--
-- Name: COLUMN diet_goals.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_goals.updated_at IS '更新时间';


--
-- Name: diet_records; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.diet_records (
    id integer NOT NULL,
    user_id integer NOT NULL,
    record_date date NOT NULL,
    meal_type character varying(16) NOT NULL,
    food_id integer,
    food_name character varying(120) NOT NULL,
    amount_g numeric(10,1) NOT NULL,
    unit_name character varying(32) DEFAULT ''::character varying NOT NULL,
    unit_count numeric(10,2),
    energy_kcal numeric(10,1) DEFAULT 0 NOT NULL,
    protein_g numeric(10,1) DEFAULT 0 NOT NULL,
    fat_g numeric(10,1) DEFAULT 0 NOT NULL,
    carb_g numeric(10,1) DEFAULT 0 NOT NULL,
    fiber_g numeric(10,1),
    sodium_mg numeric(10,1),
    note character varying(200) DEFAULT ''::character varying NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_diet_records_amount CHECK (((amount_g > (0)::numeric) AND (amount_g <= (5000)::numeric))),
    CONSTRAINT ck_diet_records_meal_type CHECK (((meal_type)::text = ANY ((ARRAY['breakfast'::character varying, 'lunch'::character varying, 'dinner'::character varying, 'snack'::character varying])::text[]))),
    CONSTRAINT ck_diet_records_unit_count CHECK (((unit_count IS NULL) OR ((unit_count > (0)::numeric) AND (unit_count <= (999)::numeric))))
);


--
-- Name: TABLE diet_records; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.diet_records IS '饮食记录（一条 = 某天某餐吃的一份食物，营养值写入时按食物库快照）';


--
-- Name: COLUMN diet_records.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.id IS '主键';


--
-- Name: COLUMN diet_records.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.user_id IS '归属用户 FK，删除账号时级联删除';


--
-- Name: COLUMN diet_records.record_date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.record_date IS '进食日期（YYYY-MM-DD）';


--
-- Name: COLUMN diet_records.meal_type; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.meal_type IS '餐次：breakfast 早餐 / lunch 午餐 / dinner 晚餐 / snack 加餐';


--
-- Name: COLUMN diet_records.food_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.food_id IS '关联食物 FK，可空（自定义食物删除后置空，记录保留快照）';


--
-- Name: COLUMN diet_records.food_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.food_name IS '食物名称快照';


--
-- Name: COLUMN diet_records.amount_g; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.amount_g IS '食用量（可食部克数，1~5000）';


--
-- Name: COLUMN diet_records.unit_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.unit_name IS '录入所用份量名称（可空；为空表示直接按克数录入）';


--
-- Name: COLUMN diet_records.unit_count; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.unit_count IS '份数（可空，如 1 碗 = 1）';


--
-- Name: COLUMN diet_records.energy_kcal; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.energy_kcal IS '本次摄入热量（kcal）';


--
-- Name: COLUMN diet_records.protein_g; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.protein_g IS '本次摄入蛋白质（g）';


--
-- Name: COLUMN diet_records.fat_g; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.fat_g IS '本次摄入脂肪（g）';


--
-- Name: COLUMN diet_records.carb_g; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.carb_g IS '本次摄入碳水化合物（g）';


--
-- Name: COLUMN diet_records.fiber_g; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.fiber_g IS '本次摄入膳食纤维（g），可空';


--
-- Name: COLUMN diet_records.sodium_mg; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.sodium_mg IS '本次摄入钠（mg），可空';


--
-- Name: COLUMN diet_records.note; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.note IS '备注，可空';


--
-- Name: COLUMN diet_records.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.created_at IS '创建时间';


--
-- Name: COLUMN diet_records.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.diet_records.updated_at IS '更新时间';


--
-- Name: diet_records_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.diet_records ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.diet_records_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: files; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.files (
    id integer NOT NULL,
    user_id integer NOT NULL,
    purpose character varying(32) DEFAULT 'other'::character varying NOT NULL,
    storage_key character varying(160) NOT NULL,
    thumb_key character varying(160) DEFAULT ''::character varying NOT NULL,
    mime character varying(32) DEFAULT 'image/webp'::character varying NOT NULL,
    size_bytes integer NOT NULL,
    width integer NOT NULL,
    height integer NOT NULL,
    sha256 character varying(64) NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE files; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.files IS '统一文件模块：用户上传文件元数据（原图与缩略图 key、尺寸、哈希）';


--
-- Name: COLUMN files.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.files.id IS '主键';


--
-- Name: COLUMN files.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.files.user_id IS '上传用户 FK，删除账号时级联删除';


--
-- Name: COLUMN files.purpose; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.files.purpose IS '用途：body_photo 身材照片 / diet_photo 饮食照片 / training_photo 训练照片 / exercise_photo 动作库图片 / avatar 头像 / other 其他';


--
-- Name: COLUMN files.storage_key; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.files.storage_key IS '原图对象 key（YYYY/MM/<uuid>.webp）';


--
-- Name: COLUMN files.thumb_key; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.files.thumb_key IS '缩略图对象 key（YYYY/MM/<uuid>-thumb.webp）';


--
-- Name: COLUMN files.mime; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.files.mime IS 'MIME 类型（统一为 image/webp）';


--
-- Name: COLUMN files.size_bytes; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.files.size_bytes IS '原图字节数';


--
-- Name: COLUMN files.width; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.files.width IS '原图宽 px';


--
-- Name: COLUMN files.height; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.files.height IS '原图高 px';


--
-- Name: COLUMN files.sha256; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.files.sha256 IS '原图（WebP）内容 sha256';


--
-- Name: COLUMN files.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.files.created_at IS '上传时间';


--
-- Name: files_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.files_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: files_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.files_id_seq OWNED BY public.files.id;


--
-- Name: health_profile; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.health_profile (
    id integer NOT NULL,
    user_id integer NOT NULL,
    set_id character varying(16) NOT NULL,
    skill_key character varying(48) NOT NULL,
    aspect character varying(32) NOT NULL,
    local_key character varying(64) NOT NULL,
    label character varying(120) DEFAULT ''::character varying NOT NULL,
    hint character varying(120) DEFAULT ''::character varying NOT NULL,
    placeholder character varying(120) DEFAULT ''::character varying NOT NULL,
    max_length integer DEFAULT 200 NOT NULL,
    answer text,
    sort_order integer DEFAULT 0 NOT NULL,
    set_generated_at timestamp without time zone NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_health_profile_aspect CHECK (((aspect)::text = ANY (ARRAY[('cycle'::character varying)::text, ('diet'::character varying)::text, ('environment'::character varying)::text, ('exercise'::character varying)::text, ('goal'::character varying)::text, ('lifestyle'::character varying)::text, ('medical'::character varying)::text, ('other'::character varying)::text, ('posture'::character varying)::text, ('preference'::character varying)::text, ('psych'::character varying)::text, ('sleep'::character varying)::text, ('sport'::character varying)::text, ('training'::character varying)::text]))),
    CONSTRAINT ck_health_profile_max_length CHECK (((max_length >= 50) AND (max_length <= 255)))
);


--
-- Name: TABLE health_profile; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.health_profile IS '健康档案（按专项 skill 分套，一行一道题的开放式答案）';


--
-- Name: COLUMN health_profile.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.health_profile.id IS '主键';


--
-- Name: COLUMN health_profile.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.health_profile.user_id IS '用户主键 + FK，删除账号时级联删除';


--
-- Name: COLUMN health_profile.set_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.health_profile.set_id IS '一套专项问题的 id；同一用户内唯一标识一套';


--
-- Name: COLUMN health_profile.skill_key; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.health_profile.skill_key IS '生成这套题的档案专项 skill key，见 app/modules/profile/aspect_skills.py';


--
-- Name: COLUMN health_profile.aspect; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.health_profile.aspect IS '档案方面，必须是该 skill 允许的 aspect';


--
-- Name: COLUMN health_profile.local_key; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.health_profile.local_key IS '套内题号 q1、q2...；页面题数不设上限';


--
-- Name: COLUMN health_profile.label; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.health_profile.label IS '题目标题';


--
-- Name: COLUMN health_profile.hint; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.health_profile.hint IS '填写提示';


--
-- Name: COLUMN health_profile.placeholder; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.health_profile.placeholder IS '占位文案';


--
-- Name: COLUMN health_profile.max_length; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.health_profile.max_length IS '答案最大字数（50~255）';


--
-- Name: COLUMN health_profile.answer; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.health_profile.answer IS '用户文本答案；为空表示题目已生成但未回答';


--
-- Name: COLUMN health_profile.sort_order; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.health_profile.sort_order IS '同一套内的展示顺序';


--
-- Name: COLUMN health_profile.set_generated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.health_profile.set_generated_at IS '这套问题的生成时间';


--
-- Name: COLUMN health_profile.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.health_profile.created_at IS '创建时间';


--
-- Name: COLUMN health_profile.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.health_profile.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: health_profile_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.health_profile_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: health_profile_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.health_profile_id_seq OWNED BY public.health_profile.id;


--
-- Name: job_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.job_runs (
    id integer NOT NULL,
    job_id integer,
    job_key character varying(64) NOT NULL,
    source character varying(16) NOT NULL,
    status character varying(16) NOT NULL,
    started_at timestamp without time zone NOT NULL,
    finished_at timestamp without time zone,
    duration_ms integer DEFAULT 0 NOT NULL,
    message character varying(500),
    detail jsonb,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_job_runs_source CHECK (((source)::text = ANY (ARRAY[('schedule'::character varying)::text, ('manual'::character varying)::text, ('cli'::character varying)::text]))),
    CONSTRAINT ck_job_runs_status CHECK (((status)::text = ANY (ARRAY[('running'::character varying)::text, ('success'::character varying)::text, ('failed'::character varying)::text, ('skipped'::character varying)::text])))
);


--
-- Name: TABLE job_runs; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.job_runs IS '定时任务执行记录（触发来源、结果、耗时与摘要）';


--
-- Name: COLUMN job_runs.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.job_runs.id IS '主键';


--
-- Name: COLUMN job_runs.job_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.job_runs.job_id IS '所属任务 FK，可空（命令行执行未挂任务定义时为空）';


--
-- Name: COLUMN job_runs.job_key; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.job_runs.job_key IS '任务键';


--
-- Name: COLUMN job_runs.source; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.job_runs.source IS '触发来源：schedule / manual / cli';


--
-- Name: COLUMN job_runs.status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.job_runs.status IS '结果：running / success / failed / skipped';


--
-- Name: COLUMN job_runs.started_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.job_runs.started_at IS '开始时间';


--
-- Name: COLUMN job_runs.finished_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.job_runs.finished_at IS '结束时间';


--
-- Name: COLUMN job_runs.duration_ms; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.job_runs.duration_ms IS '耗时 ms';


--
-- Name: COLUMN job_runs.message; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.job_runs.message IS '结果摘要或失败原因';


--
-- Name: COLUMN job_runs.detail; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.job_runs.detail IS '执行明细 JSON（如生成份数、失败条目）';


--
-- Name: COLUMN job_runs.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.job_runs.created_at IS '创建时间';


--
-- Name: job_runs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.job_runs ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.job_runs_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: knowledge_bases; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.knowledge_bases (
    id integer NOT NULL,
    kb_key character varying(48) NOT NULL,
    name character varying(48) NOT NULL,
    description character varying(200) DEFAULT ''::character varying NOT NULL,
    category character varying(24) DEFAULT 'custom'::character varying NOT NULL,
    status character varying(16) DEFAULT 'active'::character varying NOT NULL,
    sort_order integer DEFAULT 0 NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE knowledge_bases; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.knowledge_bases IS '内置知识库（管理员维护，供角色授权与 RAG 检索）';


--
-- Name: COLUMN knowledge_bases.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_bases.id IS '主键';


--
-- Name: COLUMN knowledge_bases.kb_key; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_bases.kb_key IS '知识库键，小写字母/数字/下划线，创建后不可修改';


--
-- Name: COLUMN knowledge_bases.name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_bases.name IS '知识库名称';


--
-- Name: COLUMN knowledge_bases.description; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_bases.description IS '知识库描述（放什么内容、适合回答什么问题）';


--
-- Name: COLUMN knowledge_bases.category; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_bases.category IS '分类：fitness/exercise/sex_diff/nutrition/sports_nutrition/recovery/custom';


--
-- Name: COLUMN knowledge_bases.status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_bases.status IS '状态：active 启用 / disabled 停用';


--
-- Name: COLUMN knowledge_bases.sort_order; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_bases.sort_order IS '列表排序，小的在前';


--
-- Name: COLUMN knowledge_bases.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_bases.created_at IS '创建时间';


--
-- Name: COLUMN knowledge_bases.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_bases.updated_at IS '更新时间';


--
-- Name: knowledge_bases_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.knowledge_bases ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.knowledge_bases_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: knowledge_chunks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.knowledge_chunks (
    id integer NOT NULL,
    kb_id integer NOT NULL,
    document_id integer NOT NULL,
    ordinal integer NOT NULL,
    heading_path character varying(400) DEFAULT ''::character varying NOT NULL,
    start_offset integer NOT NULL,
    end_offset integer NOT NULL,
    text text NOT NULL,
    text_hash character varying(64) NOT NULL,
    embedding public.vector(1024),
    embedding_model character varying(64),
    embedding_at timestamp without time zone,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_knowledge_chunks_offsets CHECK (((start_offset >= 0) AND (end_offset >= start_offset)))
);


--
-- Name: TABLE knowledge_chunks; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.knowledge_chunks IS '内置知识块（Markdown 切块，供关键词 + 向量检索与块级续读）';


--
-- Name: COLUMN knowledge_chunks.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_chunks.id IS '主键';


--
-- Name: COLUMN knowledge_chunks.kb_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_chunks.kb_id IS '所属知识库，冗余自文档，便于按库过滤';


--
-- Name: COLUMN knowledge_chunks.document_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_chunks.document_id IS '所属文档，对应 knowledge_documents.id';


--
-- Name: COLUMN knowledge_chunks.ordinal; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_chunks.ordinal IS '文档内块序号，从 0 开始';


--
-- Name: COLUMN knowledge_chunks.heading_path; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_chunks.heading_path IS '所属标题路径，如“训练原理/渐进超负荷”';


--
-- Name: COLUMN knowledge_chunks.start_offset; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_chunks.start_offset IS '块在文档原文中的起始字符下标（左闭）';


--
-- Name: COLUMN knowledge_chunks.end_offset; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_chunks.end_offset IS '块在文档原文中的结束字符下标（右开）';


--
-- Name: COLUMN knowledge_chunks.text; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_chunks.text IS '块文本，等于文档原文[start_offset:end_offset]';


--
-- Name: COLUMN knowledge_chunks.text_hash; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_chunks.text_hash IS '块文本 sha256，用于去重与重建时复用块 id 和向量';


--
-- Name: COLUMN knowledge_chunks.embedding; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_chunks.embedding IS '块向量（1024 维，余弦距离），仅 PostgreSQL pgvector 使用';


--
-- Name: COLUMN knowledge_chunks.embedding_model; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_chunks.embedding_model IS '向量模型别名';


--
-- Name: COLUMN knowledge_chunks.embedding_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_chunks.embedding_at IS '向量写入时间';


--
-- Name: COLUMN knowledge_chunks.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_chunks.created_at IS '创建时间';


--
-- Name: knowledge_chunks_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.knowledge_chunks ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.knowledge_chunks_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: knowledge_documents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.knowledge_documents (
    id integer NOT NULL,
    kb_id integer NOT NULL,
    title character varying(120) NOT NULL,
    source character varying(160) DEFAULT ''::character varying NOT NULL,
    content text DEFAULT ''::text NOT NULL,
    content_hash character varying(64) DEFAULT ''::character varying NOT NULL,
    char_count integer DEFAULT 0 NOT NULL,
    chunk_count integer DEFAULT 0 NOT NULL,
    embedding_model character varying(80),
    indexed_at timestamp without time zone,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE knowledge_documents; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.knowledge_documents IS '内置知识库文档（只接受 Markdown 原文）';


--
-- Name: COLUMN knowledge_documents.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_documents.id IS '主键';


--
-- Name: COLUMN knowledge_documents.kb_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_documents.kb_id IS '所属知识库，对应 knowledge_bases.id';


--
-- Name: COLUMN knowledge_documents.title; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_documents.title IS '文档标题，同一知识库内唯一';


--
-- Name: COLUMN knowledge_documents.source; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_documents.source IS '来源文件名（如 xxx.md），可空';


--
-- Name: COLUMN knowledge_documents.content; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_documents.content IS '规范化后的 Markdown 原文（去 BOM、统一 LF）';


--
-- Name: COLUMN knowledge_documents.content_hash; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_documents.content_hash IS '原文 sha256，用于判断内容是否变化';


--
-- Name: COLUMN knowledge_documents.char_count; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_documents.char_count IS '原文字符数';


--
-- Name: COLUMN knowledge_documents.chunk_count; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_documents.chunk_count IS '切块数量';


--
-- Name: COLUMN knowledge_documents.embedding_model; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_documents.embedding_model IS '最近一次向量化使用的模型别名';


--
-- Name: COLUMN knowledge_documents.indexed_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_documents.indexed_at IS '最近一次切块重建时间';


--
-- Name: COLUMN knowledge_documents.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_documents.created_at IS '创建时间';


--
-- Name: COLUMN knowledge_documents.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.knowledge_documents.updated_at IS '更新时间';


--
-- Name: knowledge_documents_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.knowledge_documents ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.knowledge_documents_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: note_chunks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.note_chunks (
    id integer NOT NULL,
    note_id integer NOT NULL,
    user_id integer NOT NULL,
    ordinal integer NOT NULL,
    heading_path character varying(400) DEFAULT ''::character varying NOT NULL,
    start_offset integer NOT NULL,
    end_offset integer NOT NULL,
    text text NOT NULL,
    text_hash character varying(64) NOT NULL,
    embedding public.vector(1024),
    embedding_model character varying(64),
    embedding_at timestamp without time zone,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_note_chunks_offsets CHECK (((start_offset >= 0) AND (end_offset >= start_offset)))
);


--
-- Name: TABLE note_chunks; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.note_chunks IS '随记正文块（Markdown 切块，供块级检索与定位写入）';


--
-- Name: COLUMN note_chunks.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.note_chunks.id IS '主键';


--
-- Name: COLUMN note_chunks.note_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.note_chunks.note_id IS '随记 FK，随记物理删除时级联删除';


--
-- Name: COLUMN note_chunks.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.note_chunks.user_id IS '归属用户 FK';


--
-- Name: COLUMN note_chunks.ordinal; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.note_chunks.ordinal IS '块序号，从 0 开始，按正文顺序';


--
-- Name: COLUMN note_chunks.heading_path; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.note_chunks.heading_path IS '所属标题路径，如“训练计划/下肢”；无标题为空串';


--
-- Name: COLUMN note_chunks.start_offset; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.note_chunks.start_offset IS '块在正文中的起始字符下标（左闭）';


--
-- Name: COLUMN note_chunks.end_offset; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.note_chunks.end_offset IS '块在正文中的结束字符下标（右开）';


--
-- Name: COLUMN note_chunks.text; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.note_chunks.text IS '块文本，等于 content[start_offset:end_offset]';


--
-- Name: COLUMN note_chunks.text_hash; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.note_chunks.text_hash IS '块文本 sha256，用于版本校验与向量复用';


--
-- Name: COLUMN note_chunks.embedding; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.note_chunks.embedding IS '块文本向量（pgvector，余弦距离）；未算过为 NULL';


--
-- Name: COLUMN note_chunks.embedding_model; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.note_chunks.embedding_model IS '生成该向量的模型别名；与当前路由不一致时由回填脚本重算';


--
-- Name: COLUMN note_chunks.embedding_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.note_chunks.embedding_at IS '向量最后写入时间';


--
-- Name: COLUMN note_chunks.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.note_chunks.created_at IS '创建时间';


--
-- Name: note_chunks_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.note_chunks ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.note_chunks_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: notes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notes (
    id integer NOT NULL,
    user_id integer NOT NULL,
    title character varying(120) DEFAULT ''::character varying NOT NULL,
    note_type character varying(8) DEFAULT 'sticky'::character varying NOT NULL,
    summary character varying(255),
    content text DEFAULT ''::text NOT NULL,
    sort integer,
    deleted_at timestamp without time zone,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    color character varying(16) DEFAULT 'paper'::character varying NOT NULL,
    pinned boolean DEFAULT false NOT NULL,
    embedding public.vector(1024),
    embedding_model character varying(64),
    embedding_at timestamp without time zone,
    CONSTRAINT ck_notes_color CHECK (((color)::text = ANY (ARRAY[('paper'::character varying)::text, ('butter'::character varying)::text, ('mint'::character varying)::text, ('sky'::character varying)::text, ('blossom'::character varying)::text, ('lilac'::character varying)::text, ('peach'::character varying)::text]))),
    CONSTRAINT ck_notes_type CHECK (((note_type)::text = ANY (ARRAY[('sticky'::character varying)::text, ('note'::character varying)::text])))
);


--
-- Name: TABLE notes; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.notes IS '随记（便签 sticky / 笔记 note 同表；软删除）';


--
-- Name: COLUMN notes.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes.id IS '主键';


--
-- Name: COLUMN notes.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes.user_id IS '用户 FK，删除账号时级联删除';


--
-- Name: COLUMN notes.title; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes.title IS '标题；便签可空，笔记必填';


--
-- Name: COLUMN notes.note_type; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes.note_type IS '类型：sticky 便签 / note 笔记';


--
-- Name: COLUMN notes.summary; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes.summary IS '摘要（用户手填，可空）';


--
-- Name: COLUMN notes.content; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes.content IS '正文，Markdown 源码';


--
-- Name: COLUMN notes.sort; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes.sort IS '排序权重，越小越靠前；空=未排序，按更新时间倒序';


--
-- Name: COLUMN notes.deleted_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes.deleted_at IS '软删除时间；非空即视为已删除';


--
-- Name: COLUMN notes.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes.created_at IS '创建时间';


--
-- Name: COLUMN notes.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: COLUMN notes.color; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes.color IS '便签底色：paper/butter/mint/sky/blossom/lilac/peach；笔记不使用';


--
-- Name: COLUMN notes.pinned; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes.pinned IS '置顶：便签单独放顶部一栏，笔记排在列表最前并加标识';


--
-- Name: COLUMN notes.embedding; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes.embedding IS '标题/摘要/正文拼成的检索文本的向量（1024 维，余弦距离），AI 取数做语义召回用';


--
-- Name: COLUMN notes.embedding_model; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes.embedding_model IS '生成该向量时的模型别名；与当前 embed.notes 路由不一致时由回填脚本重算';


--
-- Name: COLUMN notes.embedding_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes.embedding_at IS '向量最后写入时间，NULL 表示还没算过';


--
-- Name: notes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.notes ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.notes_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: notes_revisions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notes_revisions (
    id integer NOT NULL,
    note_id integer NOT NULL,
    user_id integer NOT NULL,
    before_content text DEFAULT ''::text NOT NULL,
    changed_fields character varying(200) DEFAULT ''::character varying NOT NULL,
    source character varying(16) DEFAULT 'ai'::character varying NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE notes_revisions; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.notes_revisions IS '随记正文修改快照（AI 局部写前留档）';


--
-- Name: COLUMN notes_revisions.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes_revisions.id IS '主键';


--
-- Name: COLUMN notes_revisions.note_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes_revisions.note_id IS '随记 FK，随记物理删除时级联删除';


--
-- Name: COLUMN notes_revisions.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes_revisions.user_id IS '归属用户 FK';


--
-- Name: COLUMN notes_revisions.before_content; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes_revisions.before_content IS '修改前的正文（Markdown 源码）';


--
-- Name: COLUMN notes_revisions.changed_fields; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes_revisions.changed_fields IS '本次改动字段，逗号分隔';


--
-- Name: COLUMN notes_revisions.source; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes_revisions.source IS '写入口：ai / page';


--
-- Name: COLUMN notes_revisions.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.notes_revisions.created_at IS '快照时间';


--
-- Name: notes_revisions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.notes_revisions ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.notes_revisions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: period_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.period_logs (
    id integer NOT NULL,
    user_id integer NOT NULL,
    log_date date NOT NULL,
    pain_level smallint,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    note character varying(255),
    period_id integer
);


--
-- Name: TABLE period_logs; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.period_logs IS '生理周期每日日志（疼痛 / note，一天一行）';


--
-- Name: COLUMN period_logs.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.period_logs.id IS '主键';


--
-- Name: COLUMN period_logs.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.period_logs.user_id IS '用户（逻辑外键，归属校验在应用层）';


--
-- Name: COLUMN period_logs.log_date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.period_logs.log_date IS '记录日期（一天一行）';


--
-- Name: COLUMN period_logs.pain_level; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.period_logs.pain_level IS '疼痛等级 0无/1轻/2中/3重；仅经期可填，非经期为 NULL';


--
-- Name: COLUMN period_logs.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.period_logs.created_at IS '创建时间';


--
-- Name: COLUMN period_logs.note; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.period_logs.note IS '当日 note（可空）';


--
-- Name: COLUMN period_logs.period_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.period_logs.period_id IS '归属月经记录 id；非经期为 NULL';


--
-- Name: period_logs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.period_logs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: period_logs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.period_logs_id_seq OWNED BY public.period_logs.id;


--
-- Name: period_records; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.period_records (
    id integer NOT NULL,
    user_id integer NOT NULL,
    start_date date NOT NULL,
    end_date date,
    created_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE period_records; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.period_records IS '月经记录（start_date 为分段依据）';


--
-- Name: COLUMN period_records.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.period_records.id IS '主键';


--
-- Name: COLUMN period_records.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.period_records.user_id IS '用户（逻辑外键，归属校验在应用层）';


--
-- Name: COLUMN period_records.start_date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.period_records.start_date IS '月经开始日（分段依据）';


--
-- Name: COLUMN period_records.end_date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.period_records.end_date IS '结束日（可后补；经期长度 = 结束日 - 开始日 + 1）';


--
-- Name: COLUMN period_records.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.period_records.created_at IS '创建时间';


--
-- Name: period_records_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.period_records_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: period_records_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.period_records_id_seq OWNED BY public.period_records.id;


--
-- Name: period_setting; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.period_setting (
    user_id integer NOT NULL,
    cycle_length integer NOT NULL,
    period_length integer NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE period_setting; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.period_setting IS '生理周期参考值（单用户单行）';


--
-- Name: COLUMN period_setting.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.period_setting.user_id IS '主键 + FK → users.id';


--
-- Name: COLUMN period_setting.cycle_length; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.period_setting.cycle_length IS '参考周期（天）：用于当前段、预测段与补推段';


--
-- Name: COLUMN period_setting.period_length; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.period_setting.period_length IS '参考经期天数：用于当前段、预测段、补推段及未填结束日的记录';


--
-- Name: COLUMN period_setting.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.period_setting.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: reports; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.reports (
    id integer NOT NULL,
    user_id integer NOT NULL,
    period_type character varying(8) NOT NULL,
    period_start date NOT NULL,
    period_end date NOT NULL,
    status character varying(16) DEFAULT 'generating'::character varying NOT NULL,
    mode character varying(16) DEFAULT 'ai'::character varying NOT NULL,
    headline character varying(64),
    facts jsonb NOT NULL,
    narrative jsonb,
    data_hash character varying(64) DEFAULT ''::character varying NOT NULL,
    model_name character varying(64),
    prompt_version character varying(48),
    generation_ms integer DEFAULT 0 NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    error_code character varying(48),
    error_message character varying(500),
    generated_at timestamp without time zone,
    deleted_at timestamp without time zone,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_reports_mode CHECK (((mode)::text = ANY (ARRAY[('ai'::character varying)::text, ('rule'::character varying)::text]))),
    CONSTRAINT ck_reports_status CHECK (((status)::text = ANY (ARRAY[('generating'::character varying)::text, ('ready'::character varying)::text, ('failed'::character varying)::text, ('deleted'::character varying)::text]))),
    CONSTRAINT ck_reports_type CHECK (((period_type)::text = ANY (ARRAY[('weekly'::character varying)::text, ('monthly'::character varying)::text])))
);


--
-- Name: TABLE reports; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.reports IS 'AI 运动报告（周报/月报；事实快照 + 叙事 + 生成元信息）';


--
-- Name: COLUMN reports.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.id IS '主键';


--
-- Name: COLUMN reports.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.user_id IS '用户 FK，删除账号时级联删除';


--
-- Name: COLUMN reports.period_type; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.period_type IS '周期类型：weekly（周报）/ monthly（月报）';


--
-- Name: COLUMN reports.period_start; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.period_start IS '周期起始日（周报=周一，月报=1 日）';


--
-- Name: COLUMN reports.period_end; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.period_end IS '周期结束日（周报=周日，月报=月末）';


--
-- Name: COLUMN reports.status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.status IS '状态：generating / ready / failed / deleted';


--
-- Name: COLUMN reports.mode; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.mode IS '生成方式：ai（模型叙事）/ rule（无数据规则文案，不调模型）';


--
-- Name: COLUMN reports.headline; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.headline IS '一句话主题（列表展示冗余）';


--
-- Name: COLUMN reports.facts; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.facts IS '生成时的事实快照（确定性计算，含指标字典）';


--
-- Name: COLUMN reports.narrative; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.narrative IS 'AI 结构化叙事（headline/summary/highlights 等）';


--
-- Name: COLUMN reports.data_hash; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.data_hash IS 'facts 的 SHA-256，用于过期检测';


--
-- Name: COLUMN reports.model_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.model_name IS '生成所用模型';


--
-- Name: COLUMN reports.prompt_version; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.prompt_version IS '提示词版本 ID（如 weekly_report.v1）';


--
-- Name: COLUMN reports.generation_ms; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.generation_ms IS '生成耗时 ms';


--
-- Name: COLUMN reports.attempts; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.attempts IS '自动生成尝试次数（定时任务重试上限用）';


--
-- Name: COLUMN reports.error_code; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.error_code IS '失败错误码';


--
-- Name: COLUMN reports.error_message; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.error_message IS '失败信息';


--
-- Name: COLUMN reports.generated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.generated_at IS '生成完成时间';


--
-- Name: COLUMN reports.deleted_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.deleted_at IS '软删除时间；NULL 表示未删除';


--
-- Name: COLUMN reports.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.created_at IS '创建时间';


--
-- Name: COLUMN reports.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.reports.updated_at IS '更新时间（ORM onupdate 自动刷新；也用于判断 generating 是否卡死）';


--
-- Name: reports_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.reports ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.reports_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: scheduled_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.scheduled_jobs (
    id integer NOT NULL,
    job_key character varying(64) NOT NULL,
    name character varying(64) NOT NULL,
    trigger_type character varying(16) NOT NULL,
    trigger_expr character varying(128) NOT NULL,
    timezone character varying(48) DEFAULT 'Asia/Shanghai'::character varying NOT NULL,
    params jsonb DEFAULT '{}'::jsonb NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    misfire_grace_seconds integer,
    next_run_at timestamp without time zone,
    last_run_at timestamp without time zone,
    last_status character varying(16),
    last_message character varying(500),
    last_duration_ms integer DEFAULT 0 NOT NULL,
    run_count integer DEFAULT 0 NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_scheduled_jobs_trigger CHECK (((trigger_type)::text = ANY (ARRAY[('cron'::character varying)::text, ('date'::character varying)::text, ('interval'::character varying)::text])))
);


--
-- Name: TABLE scheduled_jobs; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.scheduled_jobs IS '定时任务定义（job_key 指向代码注册表；表达式为本表唯一事实源）';


--
-- Name: COLUMN scheduled_jobs.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.scheduled_jobs.id IS '主键';


--
-- Name: COLUMN scheduled_jobs.job_key; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.scheduled_jobs.job_key IS '任务键，对应 app/modules/system/scheduler/registry.py';


--
-- Name: COLUMN scheduled_jobs.name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.scheduled_jobs.name IS '任务显示名';


--
-- Name: COLUMN scheduled_jobs.trigger_type; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.scheduled_jobs.trigger_type IS '触发类型：cron / date / interval';


--
-- Name: COLUMN scheduled_jobs.trigger_expr; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.scheduled_jobs.trigger_expr IS '触发表达式（cron 五段式 / interval 如 10m / date 如 2026-11-20 15:40）';


--
-- Name: COLUMN scheduled_jobs.timezone; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.scheduled_jobs.timezone IS '触发时区（默认 Asia/Shanghai，避免服务器 UTC 时区错位）';


--
-- Name: COLUMN scheduled_jobs.params; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.scheduled_jobs.params IS '任务参数 JSON（结构由 registry 的参数 schema 约束）';


--
-- Name: COLUMN scheduled_jobs.enabled; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.scheduled_jobs.enabled IS '是否启用；禁用时不注册内存作业';


--
-- Name: COLUMN scheduled_jobs.misfire_grace_seconds; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.scheduled_jobs.misfire_grace_seconds IS '错过宽限秒数；可空，空则用全局 settings.scheduler_misfire_grace_seconds';


--
-- Name: COLUMN scheduled_jobs.next_run_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.scheduled_jobs.next_run_at IS '下次触发时间（由调度器回写，服务未运行时为空）';


--
-- Name: COLUMN scheduled_jobs.last_run_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.scheduled_jobs.last_run_at IS '最近一次执行时间';


--
-- Name: COLUMN scheduled_jobs.last_status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.scheduled_jobs.last_status IS '最近一次结果：running / success / failed / skipped';


--
-- Name: COLUMN scheduled_jobs.last_message; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.scheduled_jobs.last_message IS '最近一次结果摘要或失败原因';


--
-- Name: COLUMN scheduled_jobs.last_duration_ms; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.scheduled_jobs.last_duration_ms IS '最近一次耗时 ms';


--
-- Name: COLUMN scheduled_jobs.run_count; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.scheduled_jobs.run_count IS '累计执行次数（含手动）';


--
-- Name: COLUMN scheduled_jobs.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.scheduled_jobs.created_at IS '创建时间';


--
-- Name: COLUMN scheduled_jobs.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.scheduled_jobs.updated_at IS '更新时间';


--
-- Name: scheduled_jobs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.scheduled_jobs ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.scheduled_jobs_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: skill_chunks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.skill_chunks (
    id integer NOT NULL,
    skill_key character varying(48) NOT NULL,
    source character varying(120) NOT NULL,
    source_hash character varying(64) NOT NULL,
    ordinal integer NOT NULL,
    heading_path character varying(400) DEFAULT ''::character varying NOT NULL,
    start_offset integer NOT NULL,
    end_offset integer NOT NULL,
    text text NOT NULL,
    text_hash character varying(64) NOT NULL,
    embedding public.vector(1024),
    embedding_model character varying(64),
    embedding_at timestamp without time zone,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_skill_chunks_offsets CHECK (((start_offset >= 0) AND (end_offset >= start_offset)))
);


--
-- Name: TABLE skill_chunks; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.skill_chunks IS '技能知识块（Markdown 切块，供技能知识检索与块级续读）';


--
-- Name: COLUMN skill_chunks.skill_key; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_chunks.skill_key IS '技能键，对应 agent_skills.skill_key';


--
-- Name: COLUMN skill_chunks.source; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_chunks.source IS '技能包内相对路径，如 references/three-split.md';


--
-- Name: COLUMN skill_chunks.source_hash; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_chunks.source_hash IS '所属文件内容 sha256';


--
-- Name: COLUMN skill_chunks.ordinal; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_chunks.ordinal IS '文件内块序号，从 0 开始';


--
-- Name: COLUMN skill_chunks.heading_path; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_chunks.heading_path IS '所属标题路径，如“三分化/推拉腿”';


--
-- Name: COLUMN skill_chunks.start_offset; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_chunks.start_offset IS '块在文件中的起始字符下标（左闭）';


--
-- Name: COLUMN skill_chunks.end_offset; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_chunks.end_offset IS '块在文件中的结束字符下标（右开）';


--
-- Name: COLUMN skill_chunks.text; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_chunks.text IS '块文本，等于源文件[start_offset:end_offset]';


--
-- Name: COLUMN skill_chunks.text_hash; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_chunks.text_hash IS '块文本 sha256，用于去重与向量复用';


--
-- Name: COLUMN skill_chunks.embedding; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_chunks.embedding IS '块向量（1024 维，余弦距离）';


--
-- Name: COLUMN skill_chunks.embedding_model; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_chunks.embedding_model IS '向量模型别名';


--
-- Name: COLUMN skill_chunks.embedding_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_chunks.embedding_at IS '向量写入时间';


--
-- Name: skill_chunks_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.skill_chunks ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.skill_chunks_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: skill_knowledge_files; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.skill_knowledge_files (
    id integer NOT NULL,
    skill_key character varying(48) NOT NULL,
    source character varying(120) NOT NULL,
    file_hash character varying(64) NOT NULL,
    char_count integer DEFAULT 0 NOT NULL,
    chunk_count integer DEFAULT 0 NOT NULL,
    embedding_model character varying(64),
    indexed_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE skill_knowledge_files; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.skill_knowledge_files IS '技能知识库文件索引（文件级版本与块数）';


--
-- Name: COLUMN skill_knowledge_files.skill_key; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_knowledge_files.skill_key IS '技能键，对应 agent_skills.skill_key';


--
-- Name: COLUMN skill_knowledge_files.source; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_knowledge_files.source IS '技能包内相对路径，如 references/three-split.md';


--
-- Name: COLUMN skill_knowledge_files.file_hash; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_knowledge_files.file_hash IS '文件内容 sha256，用于判断是否需要重建';


--
-- Name: COLUMN skill_knowledge_files.char_count; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_knowledge_files.char_count IS '文件字符数';


--
-- Name: COLUMN skill_knowledge_files.chunk_count; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_knowledge_files.chunk_count IS '切块数量';


--
-- Name: COLUMN skill_knowledge_files.embedding_model; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_knowledge_files.embedding_model IS '当前向量所用的模型别名';


--
-- Name: COLUMN skill_knowledge_files.indexed_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.skill_knowledge_files.indexed_at IS '最近索引时间';


--
-- Name: skill_knowledge_files_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.skill_knowledge_files ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.skill_knowledge_files_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: state_appetite_record; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.state_appetite_record (
    id integer NOT NULL,
    user_id integer NOT NULL,
    date date NOT NULL,
    remark character varying(255),
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    level character varying(16),
    CONSTRAINT ck_state_appetite_level CHECK (((level IS NULL) OR ((level)::text = ANY ((ARRAY['none'::character varying, 'low'::character varying, 'normal'::character varying, 'slightly_high'::character varying, 'high'::character varying])::text[]))))
);


--
-- Name: TABLE state_appetite_record; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.state_appetite_record IS '食欲状态记录（按天，每类每天一行；五档单选）';


--
-- Name: COLUMN state_appetite_record.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_appetite_record.id IS '主键';


--
-- Name: COLUMN state_appetite_record.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_appetite_record.user_id IS '用户 FK，删除账号时级联删除';


--
-- Name: COLUMN state_appetite_record.date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_appetite_record.date IS '记录日期（同类一天一行）';


--
-- Name: COLUMN state_appetite_record.remark; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_appetite_record.remark IS '描述';


--
-- Name: COLUMN state_appetite_record.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_appetite_record.created_at IS '创建时间';


--
-- Name: COLUMN state_appetite_record.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_appetite_record.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: COLUMN state_appetite_record.level; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_appetite_record.level IS '食欲等级：none 无食欲 / low 食欲冷淡 / normal 食欲正常 / slightly_high 食欲略高 / high 食欲亢奋，可空';


--
-- Name: state_appetite_record_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.state_appetite_record ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.state_appetite_record_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: state_inflammation_record; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.state_inflammation_record (
    id integer NOT NULL,
    user_id integer NOT NULL,
    date date NOT NULL,
    star smallint,
    remark character varying(255),
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE state_inflammation_record; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.state_inflammation_record IS '炎症状态记录（按天，每类每天一行）';


--
-- Name: COLUMN state_inflammation_record.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_inflammation_record.id IS '主键';


--
-- Name: COLUMN state_inflammation_record.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_inflammation_record.user_id IS '用户 FK，删除账号时级联删除';


--
-- Name: COLUMN state_inflammation_record.date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_inflammation_record.date IS '记录日期（同类一天一行）';


--
-- Name: COLUMN state_inflammation_record.star; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_inflammation_record.star IS '星级 0~5，可空；0=最低分，null=未评';


--
-- Name: COLUMN state_inflammation_record.remark; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_inflammation_record.remark IS '描述';


--
-- Name: COLUMN state_inflammation_record.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_inflammation_record.created_at IS '创建时间';


--
-- Name: COLUMN state_inflammation_record.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_inflammation_record.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: state_inflammation_record_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.state_inflammation_record ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.state_inflammation_record_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: state_mood_record; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.state_mood_record (
    id integer NOT NULL,
    user_id integer NOT NULL,
    date date NOT NULL,
    remark character varying(255),
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    state jsonb
);


--
-- Name: TABLE state_mood_record; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.state_mood_record IS '情绪状态记录（按天，每类每天一行；四象限多选）';


--
-- Name: COLUMN state_mood_record.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_mood_record.id IS '主键';


--
-- Name: COLUMN state_mood_record.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_mood_record.user_id IS '用户 FK，删除账号时级联删除';


--
-- Name: COLUMN state_mood_record.date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_mood_record.date IS '记录日期（同类一天一行）';


--
-- Name: COLUMN state_mood_record.remark; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_mood_record.remark IS '描述';


--
-- Name: COLUMN state_mood_record.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_mood_record.created_at IS '创建时间';


--
-- Name: COLUMN state_mood_record.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_mood_record.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: COLUMN state_mood_record.state; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_mood_record.state IS '情绪状态多选：positive_high / positive_low / negative_high / negative_low 键数组，可空';


--
-- Name: state_mood_record_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.state_mood_record ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.state_mood_record_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: state_myalgia_record; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.state_myalgia_record (
    id integer NOT NULL,
    user_id integer NOT NULL,
    date date NOT NULL,
    star smallint,
    remark character varying(255),
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE state_myalgia_record; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.state_myalgia_record IS '肌肉疼痛状态记录（按天，每类每天一行）';


--
-- Name: COLUMN state_myalgia_record.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_myalgia_record.id IS '主键';


--
-- Name: COLUMN state_myalgia_record.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_myalgia_record.user_id IS '用户 FK，删除账号时级联删除';


--
-- Name: COLUMN state_myalgia_record.date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_myalgia_record.date IS '记录日期（同类一天一行）';


--
-- Name: COLUMN state_myalgia_record.star; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_myalgia_record.star IS '星级 0~5，可空；0=最低分，null=未评';


--
-- Name: COLUMN state_myalgia_record.remark; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_myalgia_record.remark IS '描述';


--
-- Name: COLUMN state_myalgia_record.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_myalgia_record.created_at IS '创建时间';


--
-- Name: COLUMN state_myalgia_record.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_myalgia_record.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: state_myalgia_record_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.state_myalgia_record ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.state_myalgia_record_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: state_recovery_record; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.state_recovery_record (
    id integer NOT NULL,
    user_id integer NOT NULL,
    date date NOT NULL,
    star smallint,
    remark character varying(255),
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE state_recovery_record; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.state_recovery_record IS '恢复状态记录（按天，每类每天一行）';


--
-- Name: COLUMN state_recovery_record.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_recovery_record.id IS '主键';


--
-- Name: COLUMN state_recovery_record.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_recovery_record.user_id IS '用户 FK，删除账号时级联删除';


--
-- Name: COLUMN state_recovery_record.date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_recovery_record.date IS '记录日期（同类一天一行）';


--
-- Name: COLUMN state_recovery_record.star; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_recovery_record.star IS '星级 0~5，可空；0=最低分，null=未评';


--
-- Name: COLUMN state_recovery_record.remark; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_recovery_record.remark IS '描述';


--
-- Name: COLUMN state_recovery_record.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_recovery_record.created_at IS '创建时间';


--
-- Name: COLUMN state_recovery_record.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.state_recovery_record.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: state_recovery_record_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.state_recovery_record ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.state_recovery_record_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: swim_notes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.swim_notes (
    id integer NOT NULL,
    swim_id integer NOT NULL,
    rating smallint,
    stroke_insight text,
    notes text
);


--
-- Name: TABLE swim_notes; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.swim_notes IS '游泳练后心得（一条游泳记录 1:1）';


--
-- Name: COLUMN swim_notes.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_notes.id IS '主键';


--
-- Name: COLUMN swim_notes.swim_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_notes.swim_id IS '所属游泳记录 FK，唯一（CASCADE）';


--
-- Name: COLUMN swim_notes.rating; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_notes.rating IS '自我评估星级 1~5';


--
-- Name: COLUMN swim_notes.stroke_insight; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_notes.stroke_insight IS '泳姿是否有感悟/进步';


--
-- Name: COLUMN swim_notes.notes; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_notes.notes IS '其他';


--
-- Name: swim_notes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.swim_notes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: swim_notes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.swim_notes_id_seq OWNED BY public.swim_notes.id;


--
-- Name: swim_records; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.swim_records (
    id integer NOT NULL,
    user_id integer NOT NULL,
    date date NOT NULL,
    distance_m integer,
    duration_s integer,
    avg_heart_rate integer,
    total_strokes integer,
    main_stroke character varying(16),
    laps integer,
    calories numeric(8,2),
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    status character varying(16) DEFAULT 'recorded'::character varying NOT NULL,
    remark character varying(255),
    avg_stroke_rate double precision,
    start_time timestamp without time zone,
    end_time timestamp without time zone,
    max_heart_rate integer,
    practice_plan text,
    CONSTRAINT ck_swim_records_status CHECK (((status)::text = ANY (ARRAY[('planned'::character varying)::text, ('recorded'::character varying)::text])))
);


--
-- Name: TABLE swim_records; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.swim_records IS '游泳记录/计划（配速/划频为派生值不落库；2026-11 支持计划态）';


--
-- Name: COLUMN swim_records.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_records.id IS '主键';


--
-- Name: COLUMN swim_records.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_records.user_id IS '用户（逻辑外键，归属校验在应用层）';


--
-- Name: COLUMN swim_records.date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_records.date IS '记录日期';


--
-- Name: COLUMN swim_records.distance_m; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_records.distance_m IS '距离（米，计划/记录态必填，接口校验）';


--
-- Name: COLUMN swim_records.duration_s; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_records.duration_s IS '时长（秒，界面按分钟录入；记录态必填，计划态可空）';


--
-- Name: COLUMN swim_records.avg_heart_rate; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_records.avg_heart_rate IS '平均心率';


--
-- Name: COLUMN swim_records.total_strokes; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_records.total_strokes IS '总划次';


--
-- Name: COLUMN swim_records.main_stroke; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_records.main_stroke IS '主泳姿（两态可空，填写时校验合法值）';


--
-- Name: COLUMN swim_records.laps; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_records.laps IS '趟数';


--
-- Name: COLUMN swim_records.calories; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_records.calories IS '消耗 kcal';


--
-- Name: COLUMN swim_records.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_records.created_at IS '创建时间';


--
-- Name: COLUMN swim_records.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_records.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: COLUMN swim_records.status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_records.status IS 'planned|recorded（计划态需距离，记录态需距离和时长）';


--
-- Name: COLUMN swim_records.remark; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_records.remark IS '备注（计划/记录均可填）';


--
-- Name: COLUMN swim_records.avg_stroke_rate; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_records.avg_stroke_rate IS '平均划频（记录态可手填，未填时仍由 total_strokes/duration 派生）';


--
-- Name: COLUMN swim_records.practice_plan; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.swim_records.practice_plan IS '练习计划（计划/记录均可填，可换行长文本，≤2000 字）';


--
-- Name: swim_records_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.swim_records_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: swim_records_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.swim_records_id_seq OWNED BY public.swim_records.id;


--
-- Name: training_library; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.training_library (
    id integer NOT NULL,
    owner_user_id integer,
    name character varying(100) NOT NULL,
    alias character varying(160) DEFAULT ''::character varying NOT NULL,
    category character varying(16) DEFAULT '力量'::character varying NOT NULL,
    body_part character varying(16) NOT NULL,
    movement_pattern character varying(16) DEFAULT ''::character varying NOT NULL,
    target_muscles character varying(255) DEFAULT ''::character varying NOT NULL,
    equipment character varying(160) DEFAULT ''::character varying NOT NULL,
    steps text DEFAULT ''::text NOT NULL,
    cues text DEFAULT ''::text NOT NULL,
    common_mistakes text DEFAULT ''::text NOT NULL,
    alternatives text DEFAULT ''::text NOT NULL,
    notes text DEFAULT ''::text NOT NULL,
    source character varying(16) DEFAULT 'user'::character varying NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    images jsonb DEFAULT '[]'::jsonb NOT NULL,
    CONSTRAINT ck_training_library_body_part CHECK (((body_part)::text = ANY ((ARRAY['胸'::character varying, '背'::character varying, '肩'::character varying, '手臂'::character varying, '下肢'::character varying, '臀部'::character varying, '核心'::character varying, '全身'::character varying, '颈部'::character varying])::text[]))),
    CONSTRAINT ck_training_library_category CHECK (((category)::text = ANY ((ARRAY['力量'::character varying, '有氧'::character varying, '拉伸与灵活性'::character varying])::text[]))),
    CONSTRAINT ck_training_library_movement_pattern CHECK (((movement_pattern)::text = ANY ((ARRAY[''::character varying, '水平推'::character varying, '垂直推'::character varying, '水平拉'::character varying, '垂直拉'::character varying, '膝主导'::character varying, '髋主导'::character varying, '单关节'::character varying, '核心'::character varying, '全身'::character varying, '拉伸'::character varying, '活动度'::character varying, '放松'::character varying])::text[])))
);


--
-- Name: TABLE training_library; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.training_library IS '健身动作库（owner_user_id 为空=官方动作，非空=用户自定义动作）';


--
-- Name: COLUMN training_library.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.id IS '主键';


--
-- Name: COLUMN training_library.owner_user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.owner_user_id IS '归属用户 FK；NULL=官方动作（全员可见，管理员维护），非空=用户自定义动作';


--
-- Name: COLUMN training_library.name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.name IS '动作名称（官方动作内唯一 / 同一用户自定义动作内唯一）';


--
-- Name: COLUMN training_library.alias; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.alias IS '别名 / 英文名，可空';


--
-- Name: COLUMN training_library.category; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.category IS '分类：力量 / 有氧 / 拉伸与灵活性';


--
-- Name: COLUMN training_library.body_part; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.body_part IS '主要部位：胸/背/肩/手臂/下肢/臀部/核心/全身/颈部';


--
-- Name: COLUMN training_library.movement_pattern; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.movement_pattern IS '动作模式：水平推/垂直推/水平拉/垂直拉/膝主导/髋主导/单关节/核心/全身/拉伸/活动度/放松，可空';


--
-- Name: COLUMN training_library.target_muscles; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.target_muscles IS '目标肌群';


--
-- Name: COLUMN training_library.equipment; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.equipment IS '所需器械';


--
-- Name: COLUMN training_library.steps; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.steps IS '动作步骤';


--
-- Name: COLUMN training_library.cues; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.cues IS '关键要点';


--
-- Name: COLUMN training_library.common_mistakes; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.common_mistakes IS '常见错误';


--
-- Name: COLUMN training_library.alternatives; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.alternatives IS '替代方案';


--
-- Name: COLUMN training_library.notes; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.notes IS '备注 / 适用场景';


--
-- Name: COLUMN training_library.source; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.source IS '来源：official 官方动作 / user 页面新建 / ai 助手新建';


--
-- Name: COLUMN training_library.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.created_at IS '创建时间';


--
-- Name: COLUMN training_library.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.updated_at IS '更新时间';


--
-- Name: COLUMN training_library.images; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library.images IS '动作图片有序 key 数组（最多 6 张，形如 exercises/<32位hex>.webp，对应 /media/<key>）';


--
-- Name: training_library_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.training_library ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.training_library_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: training_library_user_state; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.training_library_user_state (
    id integer NOT NULL,
    user_id integer NOT NULL,
    item_id integer NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    favorited boolean DEFAULT false NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE training_library_user_state; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.training_library_user_state IS '健身动作库用户状态（启用 / 收藏），无记录按 enabled=true、favorited=false 处理';


--
-- Name: COLUMN training_library_user_state.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library_user_state.id IS '主键';


--
-- Name: COLUMN training_library_user_state.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library_user_state.user_id IS '用户 FK，删除账号时级联删除';


--
-- Name: COLUMN training_library_user_state.item_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library_user_state.item_id IS '动作 FK（官方或自定义动作），删除动作时级联删除';


--
-- Name: COLUMN training_library_user_state.enabled; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library_user_state.enabled IS '是否启用；默认启用';


--
-- Name: COLUMN training_library_user_state.favorited; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library_user_state.favorited IS '是否收藏；默认未收藏';


--
-- Name: COLUMN training_library_user_state.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library_user_state.created_at IS '创建时间';


--
-- Name: COLUMN training_library_user_state.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_library_user_state.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: training_library_user_state_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.training_library_user_state_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: training_library_user_state_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.training_library_user_state_id_seq OWNED BY public.training_library_user_state.id;


--
-- Name: training_notes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.training_notes (
    id integer NOT NULL,
    training_id integer NOT NULL,
    status_text text,
    rating smallint,
    best_movement character varying(128),
    notes text,
    next_steps text
);


--
-- Name: TABLE training_notes; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.training_notes IS '健身训练心得（一条训练记录 1:1）';


--
-- Name: COLUMN training_notes.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_notes.id IS '主键';


--
-- Name: COLUMN training_notes.training_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_notes.training_id IS '所属计划 FK，唯一（CASCADE）';


--
-- Name: COLUMN training_notes.status_text; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_notes.status_text IS '旧版心得文本（2026-11-03 前数据，新 UI 不读写）';


--
-- Name: COLUMN training_notes.rating; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_notes.rating IS '自我评估星级 1~5';


--
-- Name: COLUMN training_notes.best_movement; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_notes.best_movement IS '最佳动作（最有感觉的动作）';


--
-- Name: COLUMN training_notes.notes; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_notes.notes IS '复盘/反思：发力感、质量、体能状态';


--
-- Name: COLUMN training_notes.next_steps; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_notes.next_steps IS '下一步想法：动作改动、重量突破';


--
-- Name: training_notes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.training_notes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: training_notes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.training_notes_id_seq OWNED BY public.training_notes.id;


--
-- Name: training_records_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.training_records_items (
    id integer NOT NULL,
    training_id integer NOT NULL,
    sort integer NOT NULL,
    exercise_name character varying(128) NOT NULL,
    remark character varying(255)
);


--
-- Name: TABLE training_records_items; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.training_records_items IS '健身训练动作明细（动作名称/动作备注；负荷行见 training_records_item_groups）';


--
-- Name: COLUMN training_records_items.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records_items.id IS '主键';


--
-- Name: COLUMN training_records_items.training_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records_items.training_id IS '所属计划 FK（CASCADE）';


--
-- Name: COLUMN training_records_items.sort; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records_items.sort IS '行序';


--
-- Name: COLUMN training_records_items.exercise_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records_items.exercise_name IS '动作名称（唯一必填项）';


--
-- Name: COLUMN training_records_items.remark; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records_items.remark IS '动作级备注（每行动作一句备注，可空）';


--
-- Name: training_plan_items_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.training_plan_items_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: training_plan_items_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.training_plan_items_id_seq OWNED BY public.training_records_items.id;


--
-- Name: training_records; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.training_records (
    id integer NOT NULL,
    user_id integer NOT NULL,
    date date NOT NULL,
    status character varying(16) NOT NULL,
    start_time timestamp without time zone,
    end_time timestamp without time zone,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    remark character varying(255),
    duration_s integer,
    avg_heart_rate integer,
    max_heart_rate integer,
    calories numeric(8,2),
    warm_up character varying(255),
    CONSTRAINT ck_training_records_status CHECK (((status)::text = ANY (ARRAY[('planned'::character varying)::text, ('recorded'::character varying)::text])))
);


--
-- Name: TABLE training_records; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.training_records IS '健身训练计划/记录主表（状态机 planned|recorded，一日可多计划）';


--
-- Name: COLUMN training_records.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records.id IS '主键';


--
-- Name: COLUMN training_records.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records.user_id IS '用户（逻辑外键，归属校验在应用层）';


--
-- Name: COLUMN training_records.date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records.date IS '计划日期（一日可多计划，按 id 区分）';


--
-- Name: COLUMN training_records.status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records.status IS '终态：planned|recorded';


--
-- Name: COLUMN training_records.start_time; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records.start_time IS '开始训练时刻（2026-11-03 起不再写入，仅历史 recorded 时长计算用）';


--
-- Name: COLUMN training_records.end_time; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records.end_time IS '完成训练时刻';


--
-- Name: COLUMN training_records.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records.created_at IS '创建时间';


--
-- Name: COLUMN training_records.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: COLUMN training_records.remark; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records.remark IS '备注（计划/记录均可填）';


--
-- Name: COLUMN training_records.duration_s; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records.duration_s IS '时长';


--
-- Name: COLUMN training_records.avg_heart_rate; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records.avg_heart_rate IS '平均心率';


--
-- Name: COLUMN training_records.max_heart_rate; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records.max_heart_rate IS '最大心率';


--
-- Name: COLUMN training_records.calories; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records.calories IS '消耗卡路里';


--
-- Name: COLUMN training_records.warm_up; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records.warm_up IS '热身动作（计划/记录均可填，可空）';


--
-- Name: training_plans_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.training_plans_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: training_plans_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.training_plans_id_seq OWNED BY public.training_records.id;


--
-- Name: training_records_item_groups; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.training_records_item_groups (
    id integer NOT NULL,
    item_id integer NOT NULL,
    sort integer DEFAULT 0 NOT NULL,
    weight_kg numeric(10,2),
    sets integer,
    reps character varying(32)
);


--
-- Name: TABLE training_records_item_groups; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.training_records_item_groups IS '健身动作负荷明细（一个动作可多行：重量/组数/每组个数，均可空）';


--
-- Name: COLUMN training_records_item_groups.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records_item_groups.id IS '主键';


--
-- Name: COLUMN training_records_item_groups.item_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records_item_groups.item_id IS '所属动作 FK（training_records_items.id，CASCADE）';


--
-- Name: COLUMN training_records_item_groups.sort; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records_item_groups.sort IS '同一动作内的行序';


--
-- Name: COLUMN training_records_item_groups.weight_kg; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records_item_groups.weight_kg IS '重量 kg（可空）';


--
-- Name: COLUMN training_records_item_groups.sets; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records_item_groups.sets IS '组数（可空，1~99）';


--
-- Name: COLUMN training_records_item_groups.reps; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.training_records_item_groups.reps IS '每组个数，字符串（如 "10+8+6"、"40s"，可空）';


--
-- Name: training_records_item_groups_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.training_records_item_groups_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: training_records_item_groups_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.training_records_item_groups_id_seq OWNED BY public.training_records_item_groups.id;


--
-- Name: user_access_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_access_logs (
    id integer NOT NULL,
    user_id integer NOT NULL,
    action character varying(16) NOT NULL,
    method character varying(8) DEFAULT 'GET'::character varying NOT NULL,
    path character varying(255) DEFAULT ''::character varying NOT NULL,
    query character varying(255),
    status_code integer,
    ip character varying(64),
    user_agent character varying(300),
    created_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE user_access_logs; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.user_access_logs IS '用户访问/登录痕迹（登录、失败登录、登出与页面访问）';


--
-- Name: COLUMN user_access_logs.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.user_access_logs.id IS '主键';


--
-- Name: COLUMN user_access_logs.user_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.user_access_logs.user_id IS '用户 FK，删除账号时级联删除';


--
-- Name: COLUMN user_access_logs.action; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.user_access_logs.action IS '动作：login 登录成功 / login_failed 登录失败 / logout 登出 / page 页面访问';


--
-- Name: COLUMN user_access_logs.method; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.user_access_logs.method IS 'HTTP 方法';


--
-- Name: COLUMN user_access_logs.path; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.user_access_logs.path IS '请求路径';


--
-- Name: COLUMN user_access_logs.query; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.user_access_logs.query IS '查询字符串（可空，截断 255）';


--
-- Name: COLUMN user_access_logs.status_code; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.user_access_logs.status_code IS '响应状态码（登录失败记 401）';


--
-- Name: COLUMN user_access_logs.ip; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.user_access_logs.ip IS '客户端 IP（取 X-Forwarded-For 首个）';


--
-- Name: COLUMN user_access_logs.user_agent; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.user_access_logs.user_agent IS 'User-Agent（截断 300）';


--
-- Name: COLUMN user_access_logs.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.user_access_logs.created_at IS '发生时间';


--
-- Name: user_access_logs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.user_access_logs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: user_access_logs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.user_access_logs_id_seq OWNED BY public.user_access_logs.id;


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id integer NOT NULL,
    username character varying(64) NOT NULL,
    password_hash character varying(255) NOT NULL,
    display_name character varying(64) NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    gender character varying(8),
    age integer,
    status character varying(8) DEFAULT '启用'::character varying NOT NULL,
    role character varying(8) DEFAULT '普通用户'::character varying NOT NULL,
    avatar_file_id integer,
    CONSTRAINT ck_users_role CHECK (((role)::text = ANY (ARRAY[('管理员'::character varying)::text, ('普通用户'::character varying)::text]))),
    CONSTRAINT ck_users_status CHECK (((status)::text = ANY (ARRAY[('启用'::character varying)::text, ('停用'::character varying)::text])))
);


--
-- Name: TABLE users; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.users IS '用户账号（认证 + 注册基础信息）';


--
-- Name: COLUMN users.id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.id IS '主键';


--
-- Name: COLUMN users.username; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.username IS '登录名，唯一（注册：3~32 字符）';


--
-- Name: COLUMN users.password_hash; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.password_hash IS 'bcrypt 哈希（注册：密码 ≥6 位）';


--
-- Name: COLUMN users.display_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.display_name IS '展示昵称（注册必填）';


--
-- Name: COLUMN users.created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.created_at IS '创建时间';


--
-- Name: COLUMN users.updated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.updated_at IS '更新时间（ORM onupdate 自动刷新）';


--
-- Name: COLUMN users.gender; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.gender IS '性别：男 / 女（注册下拉，可选）';


--
-- Name: COLUMN users.age; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.age IS '年龄（注册校验 1~120 整数，可选）';


--
-- Name: COLUMN users.status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.status IS '启用状态：启用 / 停用';


--
-- Name: COLUMN users.role; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.role IS '角色：管理员 / 普通用户；/system 与 /api/system 仅管理员可访问';


--
-- Name: COLUMN users.avatar_file_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.users.avatar_file_id IS '头像文件 FK（files.id，用途 avatar）；为空时显示昵称首字';


--
-- Name: users_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.users_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: users_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.users_id_seq OWNED BY public.users.id;


--
-- Name: agent_conversations id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_conversations ALTER COLUMN id SET DEFAULT nextval('public.agent_conversations_id_seq'::regclass);


--
-- Name: body_basic_goal id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.body_basic_goal ALTER COLUMN id SET DEFAULT nextval('public.body_goal_records_id_seq'::regclass);


--
-- Name: body_basic_records id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.body_basic_records ALTER COLUMN id SET DEFAULT nextval('public.body_basic_records_id_seq'::regclass);


--
-- Name: body_dimensions_goal id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.body_dimensions_goal ALTER COLUMN id SET DEFAULT nextval('public.body_target_records_id_seq'::regclass);


--
-- Name: body_dimensions_records id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.body_dimensions_records ALTER COLUMN id SET DEFAULT nextval('public.body_girth_records_id_seq'::regclass);


--
-- Name: dance_notes id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dance_notes ALTER COLUMN id SET DEFAULT nextval('public.dance_notes_id_seq'::regclass);


--
-- Name: dance_records id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dance_records ALTER COLUMN id SET DEFAULT nextval('public.dance_records_id_seq'::regclass);


--
-- Name: files id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.files ALTER COLUMN id SET DEFAULT nextval('public.files_id_seq'::regclass);


--
-- Name: health_profile id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.health_profile ALTER COLUMN id SET DEFAULT nextval('public.health_profile_id_seq'::regclass);


--
-- Name: period_logs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.period_logs ALTER COLUMN id SET DEFAULT nextval('public.period_logs_id_seq'::regclass);


--
-- Name: period_records id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.period_records ALTER COLUMN id SET DEFAULT nextval('public.period_records_id_seq'::regclass);


--
-- Name: swim_notes id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.swim_notes ALTER COLUMN id SET DEFAULT nextval('public.swim_notes_id_seq'::regclass);


--
-- Name: swim_records id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.swim_records ALTER COLUMN id SET DEFAULT nextval('public.swim_records_id_seq'::regclass);


--
-- Name: training_library_user_state id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_library_user_state ALTER COLUMN id SET DEFAULT nextval('public.training_library_user_state_id_seq'::regclass);


--
-- Name: training_notes id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_notes ALTER COLUMN id SET DEFAULT nextval('public.training_notes_id_seq'::regclass);


--
-- Name: training_records id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_records ALTER COLUMN id SET DEFAULT nextval('public.training_plans_id_seq'::regclass);


--
-- Name: training_records_item_groups id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_records_item_groups ALTER COLUMN id SET DEFAULT nextval('public.training_records_item_groups_id_seq'::regclass);


--
-- Name: training_records_items id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_records_items ALTER COLUMN id SET DEFAULT nextval('public.training_plan_items_id_seq'::regclass);


--
-- Name: user_access_logs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_access_logs ALTER COLUMN id SET DEFAULT nextval('public.user_access_logs_id_seq'::regclass);


--
-- Name: users id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users ALTER COLUMN id SET DEFAULT nextval('public.users_id_seq'::regclass);


--
-- Name: agent_chat_defaults agent_chat_defaults_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_chat_defaults
    ADD CONSTRAINT agent_chat_defaults_pkey PRIMARY KEY (id);


--
-- Name: agent_conversations agent_conversations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_conversations
    ADD CONSTRAINT agent_conversations_pkey PRIMARY KEY (id);


--
-- Name: agent_conversations agent_conversations_thread_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_conversations
    ADD CONSTRAINT agent_conversations_thread_id_key UNIQUE (thread_id);


--
-- Name: agent_persona_versions agent_persona_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_persona_versions
    ADD CONSTRAINT agent_persona_versions_pkey PRIMARY KEY (id);


--
-- Name: agent_personas agent_personas_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_personas
    ADD CONSTRAINT agent_personas_pkey PRIMARY KEY (id);


--
-- Name: agent_skill_runs agent_skill_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_skill_runs
    ADD CONSTRAINT agent_skill_runs_pkey PRIMARY KEY (id);


--
-- Name: agent_skill_versions agent_skill_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_skill_versions
    ADD CONSTRAINT agent_skill_versions_pkey PRIMARY KEY (id);


--
-- Name: agent_skills agent_skills_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_skills
    ADD CONSTRAINT agent_skills_pkey PRIMARY KEY (id);


--
-- Name: ai_feature_routes ai_feature_routes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_feature_routes
    ADD CONSTRAINT ai_feature_routes_pkey PRIMARY KEY (id);


--
-- Name: ai_models ai_models_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_models
    ADD CONSTRAINT ai_models_pkey PRIMARY KEY (id);


--
-- Name: ai_providers ai_providers_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_providers
    ADD CONSTRAINT ai_providers_pkey PRIMARY KEY (id);


--
-- Name: body_basic_goal body_basic_goal_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.body_basic_goal
    ADD CONSTRAINT body_basic_goal_pkey PRIMARY KEY (id);


--
-- Name: body_basic_records body_basic_records_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.body_basic_records
    ADD CONSTRAINT body_basic_records_pkey PRIMARY KEY (id);


--
-- Name: body_dimensions_goal body_dimensions_goal_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.body_dimensions_goal
    ADD CONSTRAINT body_dimensions_goal_pkey PRIMARY KEY (id);


--
-- Name: body_dimensions_records body_dimensions_records_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.body_dimensions_records
    ADD CONSTRAINT body_dimensions_records_pkey PRIMARY KEY (id);


--
-- Name: daily_advice daily_advice_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_advice
    ADD CONSTRAINT daily_advice_pkey PRIMARY KEY (id);


--
-- Name: dance_notes dance_notes_dance_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dance_notes
    ADD CONSTRAINT dance_notes_dance_id_key UNIQUE (dance_id);


--
-- Name: dance_notes dance_notes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dance_notes
    ADD CONSTRAINT dance_notes_pkey PRIMARY KEY (id);


--
-- Name: dance_records dance_records_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dance_records
    ADD CONSTRAINT dance_records_pkey PRIMARY KEY (id);


--
-- Name: diet_food_aliases diet_food_aliases_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.diet_food_aliases
    ADD CONSTRAINT diet_food_aliases_pkey PRIMARY KEY (id);


--
-- Name: diet_food_portions diet_food_portions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.diet_food_portions
    ADD CONSTRAINT diet_food_portions_pkey PRIMARY KEY (id);


--
-- Name: diet_foods_library diet_foods_library_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.diet_foods_library
    ADD CONSTRAINT diet_foods_library_pkey PRIMARY KEY (id);


--
-- Name: diet_goals diet_goals_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.diet_goals
    ADD CONSTRAINT diet_goals_pkey PRIMARY KEY (user_id);


--
-- Name: diet_records diet_records_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.diet_records
    ADD CONSTRAINT diet_records_pkey PRIMARY KEY (id);


--
-- Name: files files_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.files
    ADD CONSTRAINT files_pkey PRIMARY KEY (id);


--
-- Name: health_profile health_profile_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.health_profile
    ADD CONSTRAINT health_profile_pkey PRIMARY KEY (id);


--
-- Name: job_runs job_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.job_runs
    ADD CONSTRAINT job_runs_pkey PRIMARY KEY (id);


--
-- Name: knowledge_bases knowledge_bases_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_bases
    ADD CONSTRAINT knowledge_bases_pkey PRIMARY KEY (id);


--
-- Name: knowledge_chunks knowledge_chunks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_chunks
    ADD CONSTRAINT knowledge_chunks_pkey PRIMARY KEY (id);


--
-- Name: knowledge_documents knowledge_documents_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_documents
    ADD CONSTRAINT knowledge_documents_pkey PRIMARY KEY (id);


--
-- Name: note_chunks note_chunks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.note_chunks
    ADD CONSTRAINT note_chunks_pkey PRIMARY KEY (id);


--
-- Name: notes notes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notes
    ADD CONSTRAINT notes_pkey PRIMARY KEY (id);


--
-- Name: notes_revisions notes_revisions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notes_revisions
    ADD CONSTRAINT notes_revisions_pkey PRIMARY KEY (id);


--
-- Name: period_logs period_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.period_logs
    ADD CONSTRAINT period_logs_pkey PRIMARY KEY (id);


--
-- Name: period_records period_records_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.period_records
    ADD CONSTRAINT period_records_pkey PRIMARY KEY (id);


--
-- Name: period_setting period_setting_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.period_setting
    ADD CONSTRAINT period_setting_pkey PRIMARY KEY (user_id);


--
-- Name: reports reports_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reports
    ADD CONSTRAINT reports_pkey PRIMARY KEY (id);


--
-- Name: scheduled_jobs scheduled_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scheduled_jobs
    ADD CONSTRAINT scheduled_jobs_pkey PRIMARY KEY (id);


--
-- Name: skill_chunks skill_chunks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.skill_chunks
    ADD CONSTRAINT skill_chunks_pkey PRIMARY KEY (id);


--
-- Name: skill_knowledge_files skill_knowledge_files_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.skill_knowledge_files
    ADD CONSTRAINT skill_knowledge_files_pkey PRIMARY KEY (id);


--
-- Name: state_appetite_record state_appetite_record_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.state_appetite_record
    ADD CONSTRAINT state_appetite_record_pkey PRIMARY KEY (id);


--
-- Name: state_inflammation_record state_inflammation_record_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.state_inflammation_record
    ADD CONSTRAINT state_inflammation_record_pkey PRIMARY KEY (id);


--
-- Name: state_mood_record state_mood_record_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.state_mood_record
    ADD CONSTRAINT state_mood_record_pkey PRIMARY KEY (id);


--
-- Name: state_myalgia_record state_myalgia_record_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.state_myalgia_record
    ADD CONSTRAINT state_myalgia_record_pkey PRIMARY KEY (id);


--
-- Name: state_recovery_record state_recovery_record_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.state_recovery_record
    ADD CONSTRAINT state_recovery_record_pkey PRIMARY KEY (id);


--
-- Name: swim_notes swim_notes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.swim_notes
    ADD CONSTRAINT swim_notes_pkey PRIMARY KEY (id);


--
-- Name: swim_notes swim_notes_swim_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.swim_notes
    ADD CONSTRAINT swim_notes_swim_id_key UNIQUE (swim_id);


--
-- Name: swim_records swim_records_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.swim_records
    ADD CONSTRAINT swim_records_pkey PRIMARY KEY (id);


--
-- Name: training_library training_library_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_library
    ADD CONSTRAINT training_library_pkey PRIMARY KEY (id);


--
-- Name: training_library_user_state training_library_user_state_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_library_user_state
    ADD CONSTRAINT training_library_user_state_pkey PRIMARY KEY (id);


--
-- Name: training_notes training_notes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_notes
    ADD CONSTRAINT training_notes_pkey PRIMARY KEY (id);


--
-- Name: training_notes training_notes_plan_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_notes
    ADD CONSTRAINT training_notes_plan_id_key UNIQUE (training_id);


--
-- Name: training_records_items training_plan_items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_records_items
    ADD CONSTRAINT training_plan_items_pkey PRIMARY KEY (id);


--
-- Name: training_records training_plans_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_records
    ADD CONSTRAINT training_plans_pkey PRIMARY KEY (id);


--
-- Name: training_records_item_groups training_records_item_groups_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_records_item_groups
    ADD CONSTRAINT training_records_item_groups_pkey PRIMARY KEY (id);


--
-- Name: ai_feature_routes uq_ai_feature_routes_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_feature_routes
    ADD CONSTRAINT uq_ai_feature_routes_key UNIQUE (feature_key);


--
-- Name: ai_models uq_ai_models_alias; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_models
    ADD CONSTRAINT uq_ai_models_alias UNIQUE (alias);


--
-- Name: ai_providers uq_ai_providers_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_providers
    ADD CONSTRAINT uq_ai_providers_key UNIQUE (provider_key);


--
-- Name: body_basic_goal uq_body_basic_goal_user_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.body_basic_goal
    ADD CONSTRAINT uq_body_basic_goal_user_date UNIQUE (user_id, record_date);


--
-- Name: body_basic_records uq_body_basic_user_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.body_basic_records
    ADD CONSTRAINT uq_body_basic_user_date UNIQUE (user_id, record_date);


--
-- Name: body_dimensions_goal uq_body_dimensions_goal_user_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.body_dimensions_goal
    ADD CONSTRAINT uq_body_dimensions_goal_user_date UNIQUE (user_id, record_date);


--
-- Name: body_dimensions_records uq_body_dimensions_records_user_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.body_dimensions_records
    ADD CONSTRAINT uq_body_dimensions_records_user_date UNIQUE (user_id, record_date);


--
-- Name: daily_advice uq_daily_advice_user_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_advice
    ADD CONSTRAINT uq_daily_advice_user_date UNIQUE (user_id, advice_date);


--
-- Name: diet_food_aliases uq_diet_food_aliases_food_norm; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.diet_food_aliases
    ADD CONSTRAINT uq_diet_food_aliases_food_norm UNIQUE (food_id, alias_norm);


--
-- Name: diet_food_portions uq_diet_food_portions_food_unit; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.diet_food_portions
    ADD CONSTRAINT uq_diet_food_portions_food_unit UNIQUE (food_id, unit_name);


--
-- Name: health_profile uq_health_profile_user_set_local; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.health_profile
    ADD CONSTRAINT uq_health_profile_user_set_local UNIQUE (user_id, set_id, local_key);


--
-- Name: knowledge_bases uq_knowledge_bases_kb_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_bases
    ADD CONSTRAINT uq_knowledge_bases_kb_key UNIQUE (kb_key);


--
-- Name: knowledge_chunks uq_knowledge_chunks_document_id_ordinal; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_chunks
    ADD CONSTRAINT uq_knowledge_chunks_document_id_ordinal UNIQUE (document_id, ordinal);


--
-- Name: knowledge_documents uq_knowledge_documents_kb_id_title; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_documents
    ADD CONSTRAINT uq_knowledge_documents_kb_id_title UNIQUE (kb_id, title);


--
-- Name: note_chunks uq_note_chunks_note_ordinal; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.note_chunks
    ADD CONSTRAINT uq_note_chunks_note_ordinal UNIQUE (note_id, ordinal);


--
-- Name: period_logs uq_period_log_user_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.period_logs
    ADD CONSTRAINT uq_period_log_user_date UNIQUE (user_id, log_date);


--
-- Name: reports uq_reports_user_period; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reports
    ADD CONSTRAINT uq_reports_user_period UNIQUE (user_id, period_type, period_start);


--
-- Name: skill_chunks uq_skill_chunks_skill_source_ordinal; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.skill_chunks
    ADD CONSTRAINT uq_skill_chunks_skill_source_ordinal UNIQUE (skill_key, source, ordinal);


--
-- Name: skill_knowledge_files uq_skill_knowledge_files_skill_source; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.skill_knowledge_files
    ADD CONSTRAINT uq_skill_knowledge_files_skill_source UNIQUE (skill_key, source);


--
-- Name: state_appetite_record uq_state_appetite_user_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.state_appetite_record
    ADD CONSTRAINT uq_state_appetite_user_date UNIQUE (user_id, date);


--
-- Name: state_inflammation_record uq_state_inflammation_user_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.state_inflammation_record
    ADD CONSTRAINT uq_state_inflammation_user_date UNIQUE (user_id, date);


--
-- Name: state_mood_record uq_state_mood_user_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.state_mood_record
    ADD CONSTRAINT uq_state_mood_user_date UNIQUE (user_id, date);


--
-- Name: state_myalgia_record uq_state_myalgia_user_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.state_myalgia_record
    ADD CONSTRAINT uq_state_myalgia_user_date UNIQUE (user_id, date);


--
-- Name: state_recovery_record uq_state_recovery_user_date; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.state_recovery_record
    ADD CONSTRAINT uq_state_recovery_user_date UNIQUE (user_id, date);


--
-- Name: user_access_logs user_access_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_access_logs
    ADD CONSTRAINT user_access_logs_pkey PRIMARY KEY (id);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: users users_username_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_username_key UNIQUE (username);


--
-- Name: idx_health_profile_user_skill; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_health_profile_user_skill ON public.health_profile USING btree (user_id, skill_key, set_generated_at);


--
-- Name: ix_agent_conversations_user_last; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_agent_conversations_user_last ON public.agent_conversations USING btree (user_id, last_message_at DESC);


--
-- Name: ix_agent_conversations_user_pinned_last; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_agent_conversations_user_pinned_last ON public.agent_conversations USING btree (user_id, pinned DESC, last_message_at DESC);


--
-- Name: ix_agent_personas_list; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_agent_personas_list ON public.agent_personas USING btree (scope, status, sort_order);


--
-- Name: ix_agent_skill_runs_skill_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_agent_skill_runs_skill_created ON public.agent_skill_runs USING btree (skill_id, created_at DESC);


--
-- Name: ix_agent_skill_runs_user_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_agent_skill_runs_user_created ON public.agent_skill_runs USING btree (user_id, created_at DESC);


--
-- Name: ix_agent_skills_owner; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_agent_skills_owner ON public.agent_skills USING btree (owner_user_id);


--
-- Name: ix_ai_models_provider; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_models_provider ON public.ai_models USING btree (provider_id, status);


--
-- Name: ix_ai_providers_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_providers_status ON public.ai_providers USING btree (status);


--
-- Name: ix_body_basic_goal_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_body_basic_goal_user_id ON public.body_basic_goal USING btree (user_id);


--
-- Name: ix_body_basic_records_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_body_basic_records_user_id ON public.body_basic_records USING btree (user_id);


--
-- Name: ix_body_dimensions_goal_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_body_dimensions_goal_user_id ON public.body_dimensions_goal USING btree (user_id);


--
-- Name: ix_body_dimensions_records_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_body_dimensions_records_user_id ON public.body_dimensions_records USING btree (user_id);


--
-- Name: ix_dance_records_user_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_dance_records_user_date ON public.dance_records USING btree (user_id, date);


--
-- Name: ix_dance_records_user_date_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_dance_records_user_date_id ON public.dance_records USING btree (user_id, date, id);


--
-- Name: ix_dance_records_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_dance_records_user_id ON public.dance_records USING btree (user_id);


--
-- Name: ix_diet_food_aliases_food; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_diet_food_aliases_food ON public.diet_food_aliases USING btree (food_id);


--
-- Name: ix_diet_food_aliases_norm; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_diet_food_aliases_norm ON public.diet_food_aliases USING btree (alias_norm);


--
-- Name: ix_diet_food_aliases_norm_trgm; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_diet_food_aliases_norm_trgm ON public.diet_food_aliases USING gin (alias_norm public.gin_trgm_ops);


--
-- Name: ix_diet_food_portions_food; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_diet_food_portions_food ON public.diet_food_portions USING btree (food_id);


--
-- Name: ix_diet_foods_library_category; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_diet_foods_library_category ON public.diet_foods_library USING btree (category_l1, category_l2);


--
-- Name: ix_diet_foods_library_name_norm; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_diet_foods_library_name_norm ON public.diet_foods_library USING btree (name_norm);


--
-- Name: ix_diet_foods_library_name_norm_trgm; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_diet_foods_library_name_norm_trgm ON public.diet_foods_library USING gin (name_norm public.gin_trgm_ops);


--
-- Name: ix_diet_foods_library_owner; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_diet_foods_library_owner ON public.diet_foods_library USING btree (owner_user_id);


--
-- Name: ix_diet_records_food; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_diet_records_food ON public.diet_records USING btree (food_id);


--
-- Name: ix_diet_records_user_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_diet_records_user_date ON public.diet_records USING btree (user_id, record_date);


--
-- Name: ix_files_user_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_files_user_created ON public.files USING btree (user_id, created_at);


--
-- Name: ix_job_runs_job; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_job_runs_job ON public.job_runs USING btree (job_id, started_at);


--
-- Name: ix_knowledge_bases_category; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_knowledge_bases_category ON public.knowledge_bases USING btree (category);


--
-- Name: ix_knowledge_chunks_embedding; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_knowledge_chunks_embedding ON public.knowledge_chunks USING hnsw (embedding public.vector_cosine_ops) WHERE (embedding IS NOT NULL);


--
-- Name: ix_knowledge_chunks_kb_doc_ordinal; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_knowledge_chunks_kb_doc_ordinal ON public.knowledge_chunks USING btree (kb_id, document_id, ordinal);


--
-- Name: ix_knowledge_chunks_kb_text_hash; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_knowledge_chunks_kb_text_hash ON public.knowledge_chunks USING btree (kb_id, text_hash);


--
-- Name: ix_knowledge_documents_kb_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_knowledge_documents_kb_id ON public.knowledge_documents USING btree (kb_id);


--
-- Name: ix_note_chunks_embedding; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_note_chunks_embedding ON public.note_chunks USING hnsw (embedding public.vector_cosine_ops) WHERE (embedding IS NOT NULL);


--
-- Name: ix_note_chunks_note_hash; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_note_chunks_note_hash ON public.note_chunks USING btree (note_id, text_hash);


--
-- Name: ix_note_chunks_note_ordinal; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_note_chunks_note_ordinal ON public.note_chunks USING btree (note_id, ordinal);


--
-- Name: ix_notes_embedding; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notes_embedding ON public.notes USING hnsw (embedding public.vector_cosine_ops) WHERE (embedding IS NOT NULL);


--
-- Name: ix_notes_revisions_note_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notes_revisions_note_created ON public.notes_revisions USING btree (note_id, created_at);


--
-- Name: ix_notes_user_type_deleted; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notes_user_type_deleted ON public.notes USING btree (user_id, note_type, deleted_at);


--
-- Name: ix_notes_user_type_pinned; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notes_user_type_pinned ON public.notes USING btree (user_id, note_type, pinned);


--
-- Name: ix_notes_user_type_sort; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notes_user_type_sort ON public.notes USING btree (user_id, note_type, sort);


--
-- Name: ix_period_logs_period_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_period_logs_period_id ON public.period_logs USING btree (period_id);


--
-- Name: ix_period_logs_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_period_logs_user_id ON public.period_logs USING btree (user_id);


--
-- Name: ix_period_records_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_period_records_user_id ON public.period_records USING btree (user_id);


--
-- Name: ix_reports_user_period; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_reports_user_period ON public.reports USING btree (user_id, period_type, period_start DESC);


--
-- Name: ix_scheduled_jobs_key; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_scheduled_jobs_key ON public.scheduled_jobs USING btree (job_key);


--
-- Name: ix_skill_chunks_embedding; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_skill_chunks_embedding ON public.skill_chunks USING hnsw (embedding public.vector_cosine_ops) WHERE (embedding IS NOT NULL);


--
-- Name: ix_skill_chunks_skill_hash; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_skill_chunks_skill_hash ON public.skill_chunks USING btree (skill_key, text_hash);


--
-- Name: ix_skill_chunks_skill_source_ordinal; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_skill_chunks_skill_source_ordinal ON public.skill_chunks USING btree (skill_key, source, ordinal);


--
-- Name: ix_state_appetite_record_user_date_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_state_appetite_record_user_date_id ON public.state_appetite_record USING btree (user_id, date, id);


--
-- Name: ix_state_appetite_record_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_state_appetite_record_user_id ON public.state_appetite_record USING btree (user_id);


--
-- Name: ix_state_inflammation_record_user_date_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_state_inflammation_record_user_date_id ON public.state_inflammation_record USING btree (user_id, date, id);


--
-- Name: ix_state_inflammation_record_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_state_inflammation_record_user_id ON public.state_inflammation_record USING btree (user_id);


--
-- Name: ix_state_mood_record_user_date_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_state_mood_record_user_date_id ON public.state_mood_record USING btree (user_id, date, id);


--
-- Name: ix_state_mood_record_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_state_mood_record_user_id ON public.state_mood_record USING btree (user_id);


--
-- Name: ix_state_myalgia_record_user_date_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_state_myalgia_record_user_date_id ON public.state_myalgia_record USING btree (user_id, date, id);


--
-- Name: ix_state_myalgia_record_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_state_myalgia_record_user_id ON public.state_myalgia_record USING btree (user_id);


--
-- Name: ix_state_recovery_record_user_date_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_state_recovery_record_user_date_id ON public.state_recovery_record USING btree (user_id, date, id);


--
-- Name: ix_state_recovery_record_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_state_recovery_record_user_id ON public.state_recovery_record USING btree (user_id);


--
-- Name: ix_swim_records_user_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_swim_records_user_date ON public.swim_records USING btree (user_id, date);


--
-- Name: ix_swim_records_user_date_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_swim_records_user_date_id ON public.swim_records USING btree (user_id, date, id);


--
-- Name: ix_swim_records_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_swim_records_user_id ON public.swim_records USING btree (user_id);


--
-- Name: ix_training_library_owner_part; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_training_library_owner_part ON public.training_library USING btree (owner_user_id, body_part);


--
-- Name: ix_training_library_user_state_item; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_training_library_user_state_item ON public.training_library_user_state USING btree (item_id);


--
-- Name: ix_training_plan_items_plan_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_training_plan_items_plan_id ON public.training_records_items USING btree (training_id);


--
-- Name: ix_training_plans_user_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_training_plans_user_date ON public.training_records USING btree (user_id, date);


--
-- Name: ix_training_plans_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_training_plans_user_id ON public.training_records USING btree (user_id);


--
-- Name: ix_training_records_item_groups_item_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_training_records_item_groups_item_id ON public.training_records_item_groups USING btree (item_id);


--
-- Name: ix_training_records_user_date_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_training_records_user_date_id ON public.training_records USING btree (user_id, date, id);


--
-- Name: ix_user_access_logs_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_user_access_logs_created ON public.user_access_logs USING btree (created_at);


--
-- Name: ix_user_access_logs_user_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_user_access_logs_user_created ON public.user_access_logs USING btree (user_id, created_at);


--
-- Name: uq_agent_persona_versions_no; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_agent_persona_versions_no ON public.agent_persona_versions USING btree (persona_id, version_no);


--
-- Name: uq_agent_personas_system_key; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_agent_personas_system_key ON public.agent_personas USING btree (persona_key) WHERE ((scope)::text = 'system'::text);


--
-- Name: uq_agent_personas_user_key; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_agent_personas_user_key ON public.agent_personas USING btree (owner_user_id, persona_key) WHERE ((scope)::text = 'user'::text);


--
-- Name: uq_agent_skill_versions_skill_no; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_agent_skill_versions_skill_no ON public.agent_skill_versions USING btree (skill_id, version_no);


--
-- Name: uq_agent_skills_system_key; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_agent_skills_system_key ON public.agent_skills USING btree (skill_key) WHERE ((scope)::text = 'system'::text);


--
-- Name: uq_agent_skills_user_alias; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_agent_skills_user_alias ON public.agent_skills USING btree (owner_user_id, slash_alias) WHERE (((scope)::text = 'user'::text) AND (slash_alias IS NOT NULL));


--
-- Name: uq_agent_skills_user_key; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_agent_skills_user_key ON public.agent_skills USING btree (owner_user_id, skill_key) WHERE ((scope)::text = 'user'::text);


--
-- Name: uq_diet_foods_library_owner_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_diet_foods_library_owner_name ON public.diet_foods_library USING btree (owner_user_id, name_norm) WHERE (owner_user_id IS NOT NULL);


--
-- Name: uq_diet_foods_library_system_code; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_diet_foods_library_system_code ON public.diet_foods_library USING btree (food_code) WHERE ((owner_user_id IS NULL) AND (food_code IS NOT NULL));


--
-- Name: uq_files_storage_key; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_files_storage_key ON public.files USING btree (storage_key);


--
-- Name: uq_training_library_official_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_training_library_official_name ON public.training_library USING btree (name) WHERE (owner_user_id IS NULL);


--
-- Name: uq_training_library_owner_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_training_library_owner_name ON public.training_library USING btree (owner_user_id, name) WHERE (owner_user_id IS NOT NULL);


--
-- Name: uq_training_library_user_state; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_training_library_user_state ON public.training_library_user_state USING btree (user_id, item_id);


--
-- Name: agent_chat_defaults agent_chat_defaults_updated_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_chat_defaults
    ADD CONSTRAINT agent_chat_defaults_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: agent_conversations agent_conversations_persona_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_conversations
    ADD CONSTRAINT agent_conversations_persona_id_fkey FOREIGN KEY (persona_id) REFERENCES public.agent_personas(id);


--
-- Name: agent_conversations agent_conversations_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_conversations
    ADD CONSTRAINT agent_conversations_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: agent_persona_versions agent_persona_versions_persona_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_persona_versions
    ADD CONSTRAINT agent_persona_versions_persona_id_fkey FOREIGN KEY (persona_id) REFERENCES public.agent_personas(id) ON DELETE CASCADE;


--
-- Name: agent_personas agent_personas_owner_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_personas
    ADD CONSTRAINT agent_personas_owner_user_id_fkey FOREIGN KEY (owner_user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: agent_skill_runs agent_skill_runs_skill_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_skill_runs
    ADD CONSTRAINT agent_skill_runs_skill_id_fkey FOREIGN KEY (skill_id) REFERENCES public.agent_skills(id) ON DELETE CASCADE;


--
-- Name: agent_skill_runs agent_skill_runs_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_skill_runs
    ADD CONSTRAINT agent_skill_runs_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: agent_skill_versions agent_skill_versions_skill_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_skill_versions
    ADD CONSTRAINT agent_skill_versions_skill_id_fkey FOREIGN KEY (skill_id) REFERENCES public.agent_skills(id) ON DELETE CASCADE;


--
-- Name: agent_skills agent_skills_owner_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.agent_skills
    ADD CONSTRAINT agent_skills_owner_user_id_fkey FOREIGN KEY (owner_user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: ai_models ai_models_provider_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_models
    ADD CONSTRAINT ai_models_provider_id_fkey FOREIGN KEY (provider_id) REFERENCES public.ai_providers(id) ON DELETE RESTRICT;


--
-- Name: daily_advice daily_advice_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_advice
    ADD CONSTRAINT daily_advice_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: dance_notes dance_notes_dance_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dance_notes
    ADD CONSTRAINT dance_notes_dance_id_fkey FOREIGN KEY (dance_id) REFERENCES public.dance_records(id) ON DELETE CASCADE;


--
-- Name: diet_food_aliases diet_food_aliases_food_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.diet_food_aliases
    ADD CONSTRAINT diet_food_aliases_food_id_fkey FOREIGN KEY (food_id) REFERENCES public.diet_foods_library(id) ON DELETE CASCADE;


--
-- Name: diet_food_portions diet_food_portions_food_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.diet_food_portions
    ADD CONSTRAINT diet_food_portions_food_id_fkey FOREIGN KEY (food_id) REFERENCES public.diet_foods_library(id) ON DELETE CASCADE;


--
-- Name: diet_foods_library diet_foods_library_owner_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.diet_foods_library
    ADD CONSTRAINT diet_foods_library_owner_user_id_fkey FOREIGN KEY (owner_user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: diet_goals diet_goals_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.diet_goals
    ADD CONSTRAINT diet_goals_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: diet_records diet_records_food_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.diet_records
    ADD CONSTRAINT diet_records_food_id_fkey FOREIGN KEY (food_id) REFERENCES public.diet_foods_library(id) ON DELETE SET NULL;


--
-- Name: diet_records diet_records_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.diet_records
    ADD CONSTRAINT diet_records_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: files files_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.files
    ADD CONSTRAINT files_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: dance_records fk_dance_records_user_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dance_records
    ADD CONSTRAINT fk_dance_records_user_id FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: swim_records fk_swim_records_user_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.swim_records
    ADD CONSTRAINT fk_swim_records_user_id FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: training_records fk_training_records_user_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_records
    ADD CONSTRAINT fk_training_records_user_id FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: users fk_users_avatar_file; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT fk_users_avatar_file FOREIGN KEY (avatar_file_id) REFERENCES public.files(id) ON DELETE SET NULL;


--
-- Name: health_profile health_profile_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.health_profile
    ADD CONSTRAINT health_profile_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: job_runs job_runs_job_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.job_runs
    ADD CONSTRAINT job_runs_job_id_fkey FOREIGN KEY (job_id) REFERENCES public.scheduled_jobs(id) ON DELETE CASCADE;


--
-- Name: knowledge_chunks knowledge_chunks_document_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_chunks
    ADD CONSTRAINT knowledge_chunks_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.knowledge_documents(id) ON DELETE CASCADE;


--
-- Name: knowledge_chunks knowledge_chunks_kb_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_chunks
    ADD CONSTRAINT knowledge_chunks_kb_id_fkey FOREIGN KEY (kb_id) REFERENCES public.knowledge_bases(id) ON DELETE CASCADE;


--
-- Name: knowledge_documents knowledge_documents_kb_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.knowledge_documents
    ADD CONSTRAINT knowledge_documents_kb_id_fkey FOREIGN KEY (kb_id) REFERENCES public.knowledge_bases(id) ON DELETE CASCADE;


--
-- Name: note_chunks note_chunks_note_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.note_chunks
    ADD CONSTRAINT note_chunks_note_id_fkey FOREIGN KEY (note_id) REFERENCES public.notes(id) ON DELETE CASCADE;


--
-- Name: note_chunks note_chunks_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.note_chunks
    ADD CONSTRAINT note_chunks_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: notes_revisions notes_revisions_note_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notes_revisions
    ADD CONSTRAINT notes_revisions_note_id_fkey FOREIGN KEY (note_id) REFERENCES public.notes(id) ON DELETE CASCADE;


--
-- Name: notes_revisions notes_revisions_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notes_revisions
    ADD CONSTRAINT notes_revisions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: notes notes_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notes
    ADD CONSTRAINT notes_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: period_logs period_logs_period_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.period_logs
    ADD CONSTRAINT period_logs_period_id_fkey FOREIGN KEY (period_id) REFERENCES public.period_records(id) ON DELETE SET NULL;


--
-- Name: period_setting period_setting_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.period_setting
    ADD CONSTRAINT period_setting_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);


--
-- Name: reports reports_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reports
    ADD CONSTRAINT reports_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: state_appetite_record state_appetite_record_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.state_appetite_record
    ADD CONSTRAINT state_appetite_record_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: state_inflammation_record state_inflammation_record_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.state_inflammation_record
    ADD CONSTRAINT state_inflammation_record_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: state_mood_record state_mood_record_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.state_mood_record
    ADD CONSTRAINT state_mood_record_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: state_myalgia_record state_myalgia_record_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.state_myalgia_record
    ADD CONSTRAINT state_myalgia_record_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: state_recovery_record state_recovery_record_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.state_recovery_record
    ADD CONSTRAINT state_recovery_record_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: swim_notes swim_notes_swim_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.swim_notes
    ADD CONSTRAINT swim_notes_swim_id_fkey FOREIGN KEY (swim_id) REFERENCES public.swim_records(id) ON DELETE CASCADE;


--
-- Name: training_library training_library_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_library
    ADD CONSTRAINT training_library_user_id_fkey FOREIGN KEY (owner_user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: training_library_user_state training_library_user_state_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_library_user_state
    ADD CONSTRAINT training_library_user_state_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.training_library(id) ON DELETE CASCADE;


--
-- Name: training_library_user_state training_library_user_state_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_library_user_state
    ADD CONSTRAINT training_library_user_state_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: training_notes training_notes_plan_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_notes
    ADD CONSTRAINT training_notes_plan_id_fkey FOREIGN KEY (training_id) REFERENCES public.training_records(id) ON DELETE CASCADE;


--
-- Name: training_records_items training_plan_items_plan_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_records_items
    ADD CONSTRAINT training_plan_items_plan_id_fkey FOREIGN KEY (training_id) REFERENCES public.training_records(id) ON DELETE CASCADE;


--
-- Name: training_records_item_groups training_records_item_groups_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.training_records_item_groups
    ADD CONSTRAINT training_records_item_groups_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.training_records_items(id) ON DELETE CASCADE;


--
-- Name: user_access_logs user_access_logs_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_access_logs
    ADD CONSTRAINT user_access_logs_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--


