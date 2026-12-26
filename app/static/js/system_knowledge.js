/* 内置知识库管理：知识库/文档增删改、.md 上传、切块预览、重建索引与检索测试 */
(function () {
  "use strict";

  const INIT = window.INIT_KNOWLEDGE || {};
  const S = {
    kbs: [],
    current: null,
    isNewKb: false,
    docs: [],
    editingDoc: null,
    chunksFor: null,
    limits: INIT.limits || {},
  };

  const els = {};
  const $ = id => document.getElementById(id);

  function initEls() {
    ["kbList", "kbCount", "kbEmpty", "kbPanel", "kbStats", "kbTitle", "kbKeyBadge", "kbBadges",
      "fKbName", "fKbKey", "fKbCategory", "fKbStatus", "fKbSort", "fKbDescription",
      "btnSaveKb", "btnDeleteKb", "btnNewKb", "btnEmptyNew", "btnNewDoc", "btnReindex",
      "fileUpload", "docList", "docEditor", "docEditorTitle", "fDocTitle", "fDocSource",
      "fDocContent", "docHint", "btnSaveDoc", "btnCancelDoc", "chunkPanel",
      "chunkPanelTitle", "chunkList", "btnCloseChunks", "fSearchQuery", "btnSearch",
      "searchResult"].forEach(id => { els[id] = $(id); });
  }

  function fmtDate(value) {
    return String(value || "").replace("T", " ").slice(0, 16);
  }

  function kbItemHtml(kb) {
    const active = !S.isNewKb && S.current && S.current.id === kb.id ? " active" : "";
    const disabled = kb.status === "disabled";
    const stateText = disabled ? "已停用" : "启用";
    const stateClass = disabled ? "disabled" : "published";
    const initial = (kb.name || kb.kb_key || "知").trim().slice(0, 1);
    return '<button class="skill-item' + active + '" data-id="' + kb.id + '" type="button">' +
      '<span class="si-mark platform">' + App.escapeHtml(initial) + "</span>" +
      '<span class="si-text">' +
        '<span class="si-name"><span class="si-name-text">' + App.escapeHtml(kb.name) + "</span>" +
          '<span class="si-state ' + stateClass + '">' + stateText + "</span></span>" +
        '<span class="si-meta"><span class="si-slash">' + App.escapeHtml(kb.kb_key) + "</span>" +
          '<span class="si-version">' + (kb.chunk_count || 0) + " 块</span></span>" +
      "</span>" +
      '<span class="si-arrow" aria-hidden="true">&rsaquo;</span></button>';
  }

  function renderKbList() {
    els.kbCount.textContent = String(S.kbs.length);
    els.kbList.innerHTML = S.kbs.length
      ? S.kbs.map(kbItemHtml).join("")
      : '<div class="si-empty">暂无知识库</div>';
    els.kbList.querySelectorAll(".skill-item").forEach(btn => {
      btn.addEventListener("click", () => {
        selectKb(Number(btn.dataset.id));
        App.revealStacked(document.querySelector(".skills-work"));
      });
    });
  }

  function renderBadges() {
    if (!S.current || S.isNewKb) {
      els.kbBadges.innerHTML = "";
      return;
    }
    const kb = S.current;
    els.kbBadges.innerHTML =
      '<span class="badge">' + App.escapeHtml(kb.category_label || kb.category) + "</span>" +
      '<span class="badge">' + App.escapeHtml(kb.status_label || kb.status) + "</span>";
  }

  function renderKbStats() {
    const kb = S.current;
    if (!kb || S.isNewKb) {
      els.kbStats.textContent = "保存后开始添加文档";
      return;
    }
    els.kbStats.textContent =
      kb.doc_count + " 篇文档 · " + kb.chunk_count + " 块 · " + kb.char_count + " 字 · 向量 " +
      kb.vector_count + "/" + kb.chunk_count;
  }

  function showEmpty() {
    S.current = null;
    S.isNewKb = false;
    S.docs = [];
    S.editingDoc = null;
    S.chunksFor = null;
    els.kbEmpty.hidden = false;
    els.kbPanel.hidden = true;
    els.kbTitle.textContent = "选择或新建知识库";
    els.kbKeyBadge.hidden = true;
    els.kbBadges.innerHTML = "";
    renderKbList();
  }

  function resetDocPanels() {
    S.editingDoc = null;
    S.chunksFor = null;
    els.docEditor.hidden = true;
    els.chunkPanel.hidden = true;
    els.searchResult.innerHTML = "";
    els.fSearchQuery.value = "";
  }

  function fillKbForm(kb) {
    const isNew = !kb;
    els.fKbName.value = isNew ? "" : (kb.name || "");
    els.fKbKey.value = isNew ? "" : (kb.kb_key || "");
    els.fKbKey.disabled = !isNew;
    els.fKbCategory.value = isNew ? "custom" : (kb.category || "custom");
    els.fKbStatus.value = isNew ? "active" : (kb.status || "active");
    els.fKbSort.value = isNew ? "0" : String(kb.sort_order || 0);
    els.fKbDescription.value = isNew ? "" : (kb.description || "");
  }

  function selectKb(id) {
    const kb = S.kbs.find(item => item.id === Number(id));
    if (!kb) return;
    S.current = kb;
    S.isNewKb = false;
    renderKbList();
    els.kbEmpty.hidden = true;
    els.kbPanel.hidden = false;
    els.kbTitle.textContent = kb.name;
    els.kbKeyBadge.textContent = kb.kb_key;
    els.kbKeyBadge.hidden = false;
    renderBadges();
    renderKbStats();
    fillKbForm(kb);
    resetDocPanels();
    loadDocs();
  }

  function startNewKb() {
    S.current = null;
    S.isNewKb = true;
    S.docs = [];
    renderKbList();
    els.kbEmpty.hidden = true;
    els.kbPanel.hidden = false;
    els.kbTitle.textContent = "新建知识库";
    els.kbKeyBadge.hidden = true;
    els.kbBadges.innerHTML = "";
    fillKbForm(null);
    resetDocPanels();
    renderKbStats();
    els.docList.innerHTML = '<div class="kb-doc-empty">先保存知识库，再上传或新建 Markdown 文档。</div>';
    els.fKbName.focus();
  }

  async function loadKbs(selectId) {
    const data = await App.api("/api/knowledge/kbs");
    S.kbs = data.list || [];
    const targetId = selectId || (S.current && !S.isNewKb ? S.current.id : null);
    if (targetId && S.kbs.some(item => item.id === Number(targetId))) {
      selectKb(Number(targetId));
    } else if (S.kbs.length && !S.isNewKb) {
      selectKb(S.kbs[0].id);
    } else if (!S.isNewKb) {
      showEmpty();
    } else {
      renderKbList();
    }
  }

  async function refreshCurrentKb() {
    if (!S.current || S.isNewKb) return;
    try {
      const kb = await App.api("/api/knowledge/kbs/" + S.current.id);
      S.current = kb;
      S.kbs = S.kbs.map(item => (item.id === kb.id ? kb : item));
      els.kbTitle.textContent = kb.name;
      renderKbStats();
      renderBadges();
      renderKbList();
    } catch (err) {
      App.toast(err.message, true);
    }
  }

  async function saveKb() {
    const isNew = S.isNewKb || !S.current;
    const name = els.fKbName.value.trim();
    const kbKey = els.fKbKey.value.trim().toLowerCase();
    if (!name) { App.toast("请填写知识库名称", true); return; }
    if (isNew && !/^[a-z][a-z0-9_]{0,47}$/.test(kbKey)) {
      App.toast("知识库键须以小写字母开头，仅含小写字母、数字、下划线", true);
      return;
    }
    const body = {
      name: name,
      description: els.fKbDescription.value.trim(),
      category: els.fKbCategory.value,
      status: els.fKbStatus.value,
      sort_order: Number(els.fKbSort.value || 0),
    };
    if (isNew) body.kb_key = kbKey;
    els.btnSaveKb.disabled = true;
    try {
      let saved;
      if (isNew) {
        saved = await App.api("/api/knowledge/kbs", { method: "POST", body: body });
        App.alertDialog({ title: "创建成功", message: "知识库已创建" });
      } else {
        saved = await App.api("/api/knowledge/kbs/" + S.current.id, { method: "PUT", body: body });
        App.alertDialog({ title: "保存成功", message: "知识库已保存，已生效" });
      }
      S.isNewKb = false;
      S.current = saved;
      await loadKbs(saved.id);
    } catch (err) {
      App.toast(err.message, true);
    } finally {
      els.btnSaveKb.disabled = false;
    }
  }

  async function deleteKb() {
    if (!S.current || S.isNewKb) return;
    const kb = S.current;
    const ok = await App.confirmDialog({
      title: "删除知识库",
      message: "删除「" + kb.name + "」及其 " + (kb.doc_count || 0) + " 篇文档、" +
        (kb.chunk_count || 0) + " 个知识块，不可恢复。",
    });
    if (!ok) return;
    try {
      await App.api("/api/knowledge/kbs/" + kb.id, { method: "DELETE" });
      S.current = null;
      App.toast("知识库已删除");
      await loadKbs();
    } catch (err) {
      App.toast(err.message, true);
    }
  }

  function renderDocs() {
    if (!S.docs.length) {
      els.docList.innerHTML =
        '<div class="kb-doc-empty">还没有文档。点击「上传 .md」或「新建文档」添加第一篇。</div>';
      return;
    }
    els.docList.innerHTML = S.docs.map(doc => {
      const meta = [
        (doc.chunk_count || 0) + " 块",
        (doc.char_count || 0) + " 字",
        doc.source || "无来源名",
        "更新 " + fmtDate(doc.updated_at),
      ].join(" · ");
      return '<div class="kb-doc-item" data-id="' + doc.id + '">' +
        '<div class="kb-doc-main">' +
          '<div class="kb-doc-title">' + App.escapeHtml(doc.title) + "</div>" +
          '<div class="kb-doc-meta">' + App.escapeHtml(meta) + "</div>" +
        "</div>" +
        '<div class="kb-doc-actions">' +
          '<button class="btn btn-ghost btn-sm" type="button" data-act="chunks" data-id="' + doc.id + '">切块</button>' +
          '<button class="btn btn-ghost btn-sm" type="button" data-act="edit" data-id="' + doc.id + '">编辑</button>' +
          '<button class="btn btn-ghost btn-sm danger" type="button" data-act="del" data-id="' + doc.id + '">删除</button>' +
        "</div>" +
      "</div>";
    }).join("");
  }

  async function loadDocs() {
    if (!S.current || S.isNewKb) return;
    try {
      const data = await App.api("/api/knowledge/kbs/" + S.current.id + "/documents");
      S.docs = data.list || [];
      renderDocs();
    } catch (err) {
      els.docList.innerHTML = '<div class="kb-doc-empty">' + App.escapeHtml(err.message) + "</div>";
    }
  }

  function openDocEditor(doc) {
    S.editingDoc = doc && doc.id ? { id: doc.id } : { id: null };
    els.docEditorTitle.textContent = doc && doc.id ? "编辑文档" : "新建文档";
    els.fDocTitle.value = doc ? (doc.title || "") : "";
    els.fDocSource.value = doc ? (doc.source || "") : "";
    els.fDocContent.value = doc ? (doc.content || "") : "";
    if (doc && doc.id) {
      els.docHint.textContent = "约 " + (doc.chunk_count || 0) + " 个知识块 · 更新于 " +
        fmtDate(doc.updated_at) + " · 保存时内容有变化才重建切块";
    } else {
      els.docHint.textContent = "只接受 Markdown 原文，单篇最多 " +
        (S.limits.max_doc_chars || 200000) + " 字符；保存时自动切块。";
    }
    els.docEditor.hidden = false;
    els.docEditor.scrollIntoView({ block: "nearest", behavior: "smooth" });
    els.fDocTitle.focus();
  }

  function closeDocEditor() {
    S.editingDoc = null;
    els.docEditor.hidden = true;
  }

  async function openDocForEdit(docId) {
    try {
      const doc = await App.api("/api/knowledge/documents/" + docId);
      openDocEditor(doc);
    } catch (err) {
      App.toast(err.message, true);
    }
  }

  async function saveDoc() {
    if (!S.current || S.isNewKb) { App.toast("请先保存知识库", true); return; }
    if (!S.editingDoc) return;
    const title = els.fDocTitle.value.trim();
    const source = els.fDocSource.value.trim();
    const content = els.fDocContent.value;
    if (!title) { App.toast("请填写文档标题", true); return; }
    if (!content.trim()) { App.toast("Markdown 内容不能为空", true); return; }
    if (content.length > (S.limits.max_doc_chars || 200000)) {
      App.toast("单篇文档最多 " + (S.limits.max_doc_chars || 200000) + " 字符，请拆分后上传", true);
      return;
    }
    els.btnSaveDoc.disabled = true;
    try {
      let saved;
      if (S.editingDoc.id) {
        saved = await App.api("/api/knowledge/documents/" + S.editingDoc.id, {
          method: "PUT", body: { title: title, source: source, content: content },
        });
      } else {
        saved = await App.api("/api/knowledge/kbs/" + S.current.id + "/documents", {
          method: "POST", body: { title: title, source: source, content: content },
        });
      }
      S.editingDoc = { id: saved.id };
      els.fDocContent.value = saved.content || content;
      els.docHint.textContent = (saved.reindexed ? "已重建切块：" : "切块未变：") +
        (saved.chunk_count || 0) + " 块 · 更新于 " + fmtDate(saved.updated_at);
      App.alertDialog({
        title: "保存成功",
        message: saved.chunk_count + " 个知识块" + (saved.reindexed ? "，已重建并生效" : "，已生效"),
      });
      await loadDocs();
      await refreshCurrentKb();
      if (S.chunksFor === saved.id) loadChunks(saved.id, saved.title);
    } catch (err) {
      App.toast(err.message, true);
    } finally {
      els.btnSaveDoc.disabled = false;
    }
  }

  async function deleteDoc(docId) {
    const doc = S.docs.find(item => item.id === docId);
    const ok = await App.confirmDialog({
      title: "删除文档",
      message: "删除「" + (doc ? doc.title : "该文档") + "」及其全部知识块，不可恢复。",
    });
    if (!ok) return;
    try {
      await App.api("/api/knowledge/documents/" + docId, { method: "DELETE" });
      if (S.editingDoc && S.editingDoc.id === docId) closeDocEditor();
      if (S.chunksFor === docId) { S.chunksFor = null; els.chunkPanel.hidden = true; }
      App.toast("文档已删除");
      await loadDocs();
      await refreshCurrentKb();
    } catch (err) {
      App.toast(err.message, true);
    }
  }

  async function uploadFile(file) {
    if (!file || !S.current || S.isNewKb) return;
    const name = (file.name || "").toLowerCase();
    if (!name.endsWith(".md") && !name.endsWith(".markdown")) {
      App.toast("只接受 Markdown 文档（.md / .markdown）", true);
      return;
    }
    const maxKb = S.limits.max_upload_kb || 512;
    if (file.size > maxKb * 1024) {
      App.toast("文件不能超过 " + maxKb + " KB", true);
      return;
    }
    const form = new FormData();
    form.append("file", file);
    try {
      const res = await fetch("/api/knowledge/kbs/" + S.current.id + "/documents/upload", {
        method: "POST",
        body: form,
      });
      if (res.status === 401) { location.href = "/login"; return; }
      let data = null;
      try { data = await res.json(); } catch (e) { /* 非 JSON 响应 */ }
      if (!res.ok) {
        throw new Error((data && data.error) || ("上传失败（" + res.status + "）"));
      }
      App.alertDialog({
        title: "上传成功",
        message: "已上传：" + data.title + "（" + (data.chunk_count || 0) + " 块）",
      });
      await loadDocs();
      await refreshCurrentKb();
    } catch (err) {
      App.toast(err.message, true);
    } finally {
      els.fileUpload.value = "";
    }
  }

  async function loadChunks(docId, title) {
    try {
      const data = await App.api("/api/knowledge/documents/" + docId + "/chunks");
      S.chunksFor = docId;
      els.chunkPanelTitle.textContent =
        "切块预览 · " + title + "（" + (data.count || 0) + " 块）";
      if (!data.chunks || !data.chunks.length) {
        els.chunkList.innerHTML = '<div class="kb-doc-empty">这篇文档没有切出知识块。</div>';
      } else {
        els.chunkList.innerHTML = data.chunks.map(chunk =>
          '<div class="kb-chunk-card">' +
            '<div class="kb-chunk-head">' +
              "<span>#" + (chunk.ordinal + 1) + "</span>" +
              "<span>" + App.escapeHtml(chunk.heading_path || "（无标题）") + "</span>" +
              "<span>" + (chunk.chars || 0) + " 字</span>" +
              "<span>" + chunk.start_offset + "–" + chunk.end_offset + "</span>" +
              "<span>hash " + App.escapeHtml(String(chunk.text_hash || "").slice(0, 8)) + "</span>" +
            "</div>" +
            '<pre class="kb-chunk-text">' + App.escapeHtml(chunk.text || "") + "</pre>" +
          "</div>"
        ).join("");
      }
      els.chunkPanel.hidden = false;
      els.chunkPanel.scrollIntoView({ block: "nearest", behavior: "smooth" });
    } catch (err) {
      App.toast(err.message, true);
    }
  }

  async function reindexKb() {
    if (!S.current || S.isNewKb) return;
    els.btnReindex.disabled = true;
    try {
      const data = await App.api("/api/knowledge/kbs/" + S.current.id + "/reindex", { method: "POST" });
      App.alertDialog({
        title: "重建完成",
        message: "已重建：" + data.documents + " 篇文档 / " + data.chunks + " 块" +
          (data.embedding_scheduled ? "，向量化已排队" : ""),
      });
      await loadDocs();
      await refreshCurrentKb();
      if (S.chunksFor) {
        const doc = S.docs.find(item => item.id === S.chunksFor);
        if (doc) loadChunks(doc.id, doc.title);
      }
    } catch (err) {
      App.toast(err.message, true);
    } finally {
      els.btnReindex.disabled = false;
    }
  }

  function renderSearchResult(data) {
    const r = data.retrieval || {};
    const summary = [
      "模式 " + (data.mode || "empty"),
      "关键词命中 " + (r.keyword_hits || 0),
      "向量补位 " + (r.vector_hits || 0),
      "返回 " + (data.count || 0) + " 块",
    ];
    if (r.truncated) summary.push("已按字数预算裁剪");
    if (data.cached) summary.push("缓存命中");
    if (!data.chunks || !data.chunks.length) {
      els.searchResult.innerHTML =
        '<div class="kb-search-summary">' + App.escapeHtml(summary.join(" · ")) + "</div>" +
        '<div class="kb-empty-note">' + App.escapeHtml(data.note || "没有命中知识块") + "</div>";
      return;
    }
    els.searchResult.innerHTML =
      '<div class="kb-search-summary">' + App.escapeHtml(summary.join(" · ")) + "</div>" +
      data.chunks.map(chunk => {
        const matched = chunk.matched_by === "vector" ? "向量" : "关键词";
        const head = [];
        head.push('<span class="kb-tag' + (chunk.matched_by === "vector" ? "" : " muted") + '">' +
          matched + "</span>");
        if (chunk.score != null) head.push("<span>得分 " + chunk.score + "</span>");
        head.push("<span>" + App.escapeHtml(chunk.document_title || "") + "</span>");
        head.push("<span>· " + App.escapeHtml(chunk.heading_path || "（无标题）") + "</span>");
        head.push("<span>· #" + (chunk.ordinal + 1) + " · " + (chunk.chars || 0) + " 字" +
          (chunk.truncated ? "（已截断）" : "") + "</span>");
        return '<div class="kb-search-card">' +
          '<div class="kb-search-head">' + head.join("") + "</div>" +
          '<div class="kb-chunk-text">' + App.escapeHtml(chunk.text || "") + "</div>" +
        "</div>";
      }).join("");
  }

  async function runSearch() {
    if (!S.current || S.isNewKb) { App.toast("请先保存知识库", true); return; }
    const query = els.fSearchQuery.value.trim();
    if (!query) { App.toast("请输入检索问题", true); return; }
    els.btnSearch.disabled = true;
    try {
      const data = await App.api("/api/knowledge/kbs/" + S.current.id + "/search-test", {
        method: "POST", body: { query: query, limit: 5 },
      });
      renderSearchResult(data);
    } catch (err) {
      els.searchResult.innerHTML = '<div class="kb-empty-note">' + App.escapeHtml(err.message) + "</div>";
    } finally {
      els.btnSearch.disabled = false;
    }
  }

  function bindEvents() {
    els.btnNewKb.addEventListener("click", startNewKb);
    els.btnEmptyNew.addEventListener("click", startNewKb);
    els.btnSaveKb.addEventListener("click", saveKb);
    els.btnDeleteKb.addEventListener("click", deleteKb);
    els.btnNewDoc.addEventListener("click", () => {
      if (!S.current || S.isNewKb) { App.toast("请先保存知识库", true); return; }
      openDocEditor(null);
    });
    els.btnReindex.addEventListener("click", reindexKb);
    els.fileUpload.addEventListener("change", () => {
      if (els.fileUpload.files && els.fileUpload.files[0]) uploadFile(els.fileUpload.files[0]);
    });
    els.btnSaveDoc.addEventListener("click", saveDoc);
    els.btnCancelDoc.addEventListener("click", closeDocEditor);
    els.btnCloseChunks.addEventListener("click", () => {
      S.chunksFor = null;
      els.chunkPanel.hidden = true;
    });
    els.btnSearch.addEventListener("click", runSearch);
    els.fSearchQuery.addEventListener("keydown", event => {
      if (event.key === "Enter") { event.preventDefault(); runSearch(); }
    });
    els.docList.addEventListener("click", event => {
      const btn = event.target.closest("button[data-act]");
      if (!btn) return;
      const docId = Number(btn.dataset.id);
      const act = btn.dataset.act;
      if (act === "edit") openDocForEdit(docId);
      else if (act === "chunks") {
        const doc = S.docs.find(item => item.id === docId);
        loadChunks(docId, doc ? doc.title : "");
      } else if (act === "del") deleteDoc(docId);
    });
  }

  function init() {
    initEls();
    bindEvents();
    loadKbs().catch(err => App.toast(err.message, true));
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();