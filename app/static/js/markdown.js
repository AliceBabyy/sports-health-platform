/* 随记用的 Markdown 双向转换（先转义、后白名单渲染，无 XSS）：
   - App.md.toHtml(md)：Markdown → 阅读态 HTML（标题 / 列表 / 引用 / 代码 / 分割线 / GFM 表格 / 行内样式）
   - App.md.fromHtml(el)：contenteditable 的 HTML → Markdown（编辑保存时序列化）
   只服务于随记页与便签编辑器；AI 对话页仍用 agent.js 自带的极简渲染器。 */
(function () {
  const BLOCK_TAGS = new Set(['DIV', 'P', 'UL', 'OL', 'LI', 'BLOCKQUOTE', 'PRE', 'TABLE', 'H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'HR']);

  function escapeHtml(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }

  function escapeAttr(s) {
    return escapeHtml(s).replace(/`/g, '&#96;');
  }

  function unescapeMin(s) {
    return String(s).replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>')
      .replace(/&quot;/g, '"').replace(/&#39;/g, "'");
  }

  function hasBlockChild(node) {
    return Array.prototype.some.call(node.children, function (c) { return BLOCK_TAGS.has(c.tagName); });
  }

  /* ---------- Markdown → HTML ---------- */

  function inline(raw) {
    let s = escapeHtml(raw);
    const codes = [];
    // 行内代码先摘出来，避免里面的 * / ~~ 被当成强调
    s = s.replace(/`([^`]+)`/g, function (m, code) {
      codes.push(code);
      return '\u0000' + (codes.length - 1) + '\u0000';
    });
    // 链接：只放行 http(s) / 站内绝对路径 / 锚点 / mailto，其他降级为纯文本
    s = s.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, function (m, label, href) {
      const url = unescapeMin(href);
      if (!/^(https?:\/\/|\/|#|mailto:)/i.test(url)) return label;
      return '<a href="' + escapeAttr(url) + '" target="_blank" rel="noopener">' + label + '</a>';
    });
    s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    s = s.replace(/__([^_]+)__/g, '<strong>$1</strong>');
    s = s.replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em>$2</em>');
    s = s.replace(/~~([^~]+)~~/g, '<del>$1</del>');
    s = s.replace(/\u0000(\d+)\u0000/g, function (m, i) {
      return '<code>' + codes[Number(i)] + '</code>';
    });
    // 编辑器里的下划线用 <u> 表达（Markdown 无原生下划线），此处只放行这一个标签
    s = s.replace(/&lt;u&gt;/g, '<u>').replace(/&lt;\/u&gt;/g, '</u>');
    return s.replace(/\n/g, '<br>');
  }

  function isTableSep(line) {
    return line.includes('-') && /^[\s:|-]+$/.test(line);
  }

  function splitRow(line) {
    let s = line.trim();
    if (s.startsWith('|')) s = s.slice(1);
    if (s.endsWith('|')) s = s.slice(0, -1);
    return s.split('|').map(c => c.trim());
  }

  /* opts.paraTag：段落容器标签，默认 p（阅读态）；编辑器传 div，
     让浏览器的列表 / 引用命令在块级层面操作，不生成 <p><ul> 这类非法嵌套。 */
  function toHtml(src, opts) {
    const paraTag = (opts && opts.paraTag) || 'p';
    const text = String(src == null ? '' : src).replace(/\r\n?/g, '\n');
    if (!text.trim()) return '';
    const lines = text.split('\n');
    const out = [];
    let i = 0;

    while (i < lines.length) {
      const t = lines[i].trim();
      if (!t) { i++; continue; }

      // 代码围栏
      if (/^```/.test(t)) {
        const lang = t.slice(3).trim();
        i++;
        const buf = [];
        while (i < lines.length && !/^```/.test(lines[i].trim())) { buf.push(lines[i]); i++; }
        if (i < lines.length) i++;
        out.push('<pre class="md-pre"><code' + (lang ? ' data-lang="' + escapeAttr(lang) + '"' : '') + '>' +
          escapeHtml(buf.join('\n')) + '</code></pre>');
        continue;
      }

      // GFM 表格
      if (t.startsWith('|') && i + 1 < lines.length && isTableSep(lines[i + 1].trim())) {
        const header = splitRow(t);
        i += 2;
        const body = [];
        while (i < lines.length && lines[i].trim().startsWith('|')) {
          body.push(splitRow(lines[i].trim()));
          i++;
        }
        let html = '<div class="md-table-wrap"><table><thead><tr>' +
          header.map(c => '<th>' + inline(c) + '</th>').join('') + '</tr></thead>';
        if (body.length) {
          html += '<tbody>' + body.map(r =>
            '<tr>' + r.map(c => '<td>' + inline(c) + '</td>').join('') + '</tr>').join('') + '</tbody>';
        }
        out.push(html + '</table></div>');
        continue;
      }

      // 标题
      const h = /^(#{1,6})\s+(.*)$/.exec(t);
      if (h) {
        const level = Math.min(h[1].length, 4);
        out.push('<h' + level + '>' + inline(h[2]) + '</h' + level + '>');
        i++;
        continue;
      }

      // 分割线
      if (/^(\*\s*){3,}$/.test(t) || /^(-\s*){3,}$/.test(t) || /^(_\s*){3,}$/.test(t)) {
        out.push('<hr>');
        i++;
        continue;
      }

      // 引用（连续多行合并）
      if (/^>\s?/.test(t)) {
        const buf = [];
        while (i < lines.length && /^>\s?/.test(lines[i].trim())) {
          buf.push(lines[i].trim().replace(/^>\s?/, ''));
          i++;
        }
        out.push('<blockquote>' + toHtml(buf.join('\n'), opts) + '</blockquote>');
        continue;
      }

      // 无序列表
      if (/^[-*+]\s+/.test(t)) {
        const items = [];
        while (i < lines.length && /^[-*+]\s+/.test(lines[i].trim())) {
          items.push(lines[i].trim().replace(/^[-*+]\s+/, ''));
          i++;
        }
        out.push('<ul>' + items.map(it => '<li>' + inline(it) + '</li>').join('') + '</ul>');
        continue;
      }

      // 有序列表
      if (/^\d+[.)]\s+/.test(t)) {
        const items = [];
        while (i < lines.length && /^\d+[.)]\s+/.test(lines[i].trim())) {
          items.push(lines[i].trim().replace(/^\d+[.)]\s+/, ''));
          i++;
        }
        out.push('<ol>' + items.map(it => '<li>' + inline(it) + '</li>').join('') + '</ol>');
        continue;
      }

      // 段落：连续普通行合并，行内换行保留为 <br>
      const buf = [];
      while (i < lines.length) {
        const cur = lines[i].trim();
        if (!cur) break;
        if (/^```/.test(cur) || /^(#{1,6})\s+/.test(cur) || /^>\s?/.test(cur) ||
            /^[-*+]\s+/.test(cur) || /^\d+[.)]\s+/.test(cur) ||
            (cur.startsWith('|') && i + 1 < lines.length && isTableSep(lines[i + 1].trim()))) break;
        buf.push(cur);
        i++;
      }
      if (buf.length) out.push('<' + paraTag + '>' + inline(buf.join('\n')) + '</' + paraTag + '>');
    }

    return out.join('');
  }

  /* ---------- HTML（contenteditable）→ Markdown ---------- */

  function inlineOf(node) {
    let s = '';
    node.childNodes.forEach(function (n) {
      if (n.nodeType === 3) {
        s += n.nodeValue.replace(/\u00a0/g, ' ');
        return;
      }
      if (n.nodeType !== 1) return;
      const tag = n.tagName;
      if (tag === 'BR') { s += '\n'; return; }
      if (tag === 'STRONG' || tag === 'B') { s += '**' + inlineOf(n) + '**'; return; }
      if (tag === 'EM' || tag === 'I') { s += '*' + inlineOf(n) + '*'; return; }
      if (tag === 'DEL' || tag === 'S' || tag === 'STRIKE') { s += '~~' + inlineOf(n) + '~~'; return; }
      if (tag === 'U') { s += '<u>' + inlineOf(n) + '</u>'; return; }
      if (tag === 'CODE') { s += '`' + n.textContent + '`'; return; }
      if (tag === 'A') { s += '[' + inlineOf(n) + '](' + (n.getAttribute('href') || '') + ')'; return; }
      if (tag === 'IMG') { return; }
      // 兜底：容器里出现块级子节点时按行分隔，避免整段被拍平成一行
      if (BLOCK_TAGS.has(tag)) { s += inlineOf(n) + '\n'; return; }
      s += inlineOf(n);
    });
    return s;
  }

  function listToMd(list, indent) {
    const ordered = list.tagName === 'OL';
    const items = Array.prototype.filter.call(list.children, c => c.tagName === 'LI');
    return items.map(function (li, idx) {
      const clone = li.cloneNode(true);
      const nested = Array.prototype.filter.call(clone.children, c => c.tagName === 'UL' || c.tagName === 'OL');
      nested.forEach(function (n) { n.remove(); });
      const text = inlineOf(clone).trim().replace(/\n+/g, ' ');
      let line = ' '.repeat(indent) + (ordered ? (idx + 1) + '. ' : '- ') + text;
      const parts = [line];
      nested.forEach(function (n) { parts.push(listToMd(n, indent + 2)); });
      return parts.join('\n');
    }).join('\n');
  }

  function tableToMd(table) {
    const rows = Array.prototype.slice.call(table.querySelectorAll('tr'));
    if (!rows.length) return '';
    const cellText = function (cell) {
      return inlineOf(cell).replace(/\n+/g, ' ').replace(/\|/g, '\\|').trim();
    };
    const header = Array.prototype.map.call(rows[0].children, cellText);
    if (!header.length) return '';
    const lines = [
      '| ' + header.join(' | ') + ' |',
      '| ' + header.map(function () { return '---'; }).join(' | ') + ' |',
    ];
    rows.slice(1).forEach(function (row) {
      const cells = Array.prototype.map.call(row.children, cellText);
      while (cells.length < header.length) cells.push('');
      lines.push('| ' + cells.slice(0, header.length).join(' | ') + ' |');
    });
    return lines.join('\n');
  }

  function blocksOf(node, out) {
    node.childNodes.forEach(function (n) {
      if (n.nodeType === 3) {
        const t = n.nodeValue.replace(/\u00a0/g, ' ').trim();
        if (t) out.push(t);
        return;
      }
      if (n.nodeType !== 1) return;
      const tag = n.tagName;

      if (/^H[1-6]$/.test(tag)) {
        const t = inlineOf(n).trim();
        if (t) out.push('#'.repeat(Number(tag[1])) + ' ' + t);
        return;
      }
      if (tag === 'P' || tag === 'DIV') {
        // contenteditable 里的 p / div 可能只包一行文本，也可能真包块级结构；
        // Chrome 的列表按钮会生成 <p><ul><li>…</li></ul></p> 这类非法嵌套，
        // 必须继续按块遍历，否则整段会被 inlineOf 拍平成一行，列表点与换行全丢。
        if (hasBlockChild(n)) { blocksOf(n, out); return; }
        const t = inlineOf(n).trim();
        if (t) out.push(t);
        return;
      }
      if (tag === 'UL' || tag === 'OL') {
        const t = listToMd(n, 0);
        if (t) out.push(t);
        return;
      }
      if (tag === 'BLOCKQUOTE') {
        const inner = [];
        blocksOf(n, inner);
        const body = inner.join('\n\n');
        if (body) out.push(body.split('\n').map(line => '> ' + line).join('\n'));
        return;
      }
      if (tag === 'PRE') {
        const code = n.textContent.replace(/\n+$/, '');
        if (code) out.push('```\n' + code + '\n```');
        return;
      }
      if (tag === 'HR') { out.push('---'); return; }
      if (tag === 'TABLE') {
        const t = tableToMd(n);
        if (t) out.push(t);
        return;
      }
      if (tag === 'BR') return;

      const t = inlineOf(n).trim();
      if (t) out.push(t);
    });
  }

  function fromHtml(el) {
    if (!el) return '';
    const out = [];
    blocksOf(el, out);
    return out.join('\n\n').replace(/\n{3,}/g, '\n\n').trim();
  }

  App.md = { toHtml: toHtml, fromHtml: fromHtml };
})();
