const SQLITE_ESM_URLS = [
  "https://cdn.jsdelivr.net/npm/@sqlite.org/sqlite-wasm@3.49.1-build1/index.mjs",
  "https://esm.sh/@sqlite.org/sqlite-wasm@3.49.1-build1",
];

const SQLITE_WASM_LOCATE_BASE =
  "https://cdn.jsdelivr.net/npm/@sqlite.org/sqlite-wasm@3.49.1-build1/sqlite-wasm/jswasm/";

const BOOK_QUERY_RE = /\b(?:Book|Libro)\s*(5\.1|[1-7])\b/i;
const ARTICLE_QUERY_RE = /\b(\d+(?:\.\d+){1,4})\b/g;
const FTS_TOKEN_RE = /[0-9A-Za-zÀ-ÿ]+(?:[.\-][0-9A-Za-zÀ-ÿ]+)*/g;

const CATEGORY_LABELS = {
  rulebook: "Rulebook",
  interpretation: "Interpretación",
  rfeta_regulation: "Normativa RFETA",
  bylaw: "Bylaw",
  policy: "Policy",
  appeal: "Appeal",
  rulebook_diff: "Diferencias",
  form: "Formulario",
};

const LANGUAGE_LABELS = {
  all: "Todos (EN oficial + ES RFETA)",
  en: "en — Inglés (World Archery oficial)",
  es: "es — Español (RFETA: Normativa e Interpretaciones)",
  fr: "fr — Francés",
};

const state = {
  db: null,
  sqlite3: null,
  meta: null,
  glossary: [],
  activeLanguage: "en",
  lastHighlightTerms: [],
  debounceTimer: null,
};

const dom = {
  versionBadge: document.getElementById("corpus-version-badge"),
  dbStatusBadge: document.getElementById("db-status-badge"),
  languageSelect: document.getElementById("language-select"),
  languageNoticeBanner: document.getElementById("language-notice-banner"),
  officialNotice: document.getElementById("official-language-notice"),
  loadErrorPanel: document.getElementById("load-error-panel"),
  loadErrorMessage: document.getElementById("load-error-message"),
  retryLoadBtn: document.getElementById("retry-load-btn"),

  searchForm: document.getElementById("search-form"),
  searchInput: document.getElementById("search-input"),
  clearSearchBtn: document.getElementById("clear-search-btn"),
  bookFilter: document.getElementById("book-filter"),
  categoryFilter: document.getElementById("category-filter"),
  statusFilter: document.getElementById("status-filter"),
  resetFiltersBtn: document.getElementById("reset-filters-btn"),
  glossaryHint: document.getElementById("glossary-hint"),

  resultsSummary: document.getElementById("results-summary"),
  corpusOverview: document.getElementById("corpus-overview"),
  resultsList: document.getElementById("results-list"),

  detailDialog: document.getElementById("detail-dialog"),
  detailCloseBtn: document.getElementById("detail-close-btn"),
  detailBadges: document.getElementById("detail-badges"),
  detailTitle: document.getElementById("detail-title"),
  detailMeta: document.getElementById("detail-meta"),
  detailBody: document.getElementById("detail-body"),
  detailChildrenSection: document.getElementById("detail-children-section"),
  detailChildrenList: document.getElementById("detail-children-list"),
  detailRelatedSection: document.getElementById("detail-related-section"),
  detailRelatedList: document.getElementById("detail-related-list"),
  detailTargetsSection: document.getElementById("detail-targets-section"),
  detailTargetsList: document.getElementById("detail-targets-list"),
  detailPdfLink: document.getElementById("detail-pdf-link"),

  openMcpBtn: document.getElementById("open-mcp-btn"),
  mcpDialog: document.getElementById("mcp-dialog"),
  mcpCloseBtn: document.getElementById("mcp-close-btn"),
};

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function escapeRegExp(str) {
  return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function safeExternalUrl(rawUrl) {
  if (!rawUrl || typeof rawUrl !== "string") return null;
  try {
    const parsed = new URL(rawUrl, window.location.href);
    if (parsed.protocol === "https:" || parsed.protocol === "http:") {
      return parsed.href;
    }
  } catch {
    return null;
  }
  return null;
}

function formatCategory(category) {
  return CATEGORY_LABELS[category] || category || "Documento";
}

function setDbStatus(label, variant) {
  dom.dbStatusBadge.textContent = label;
  dom.dbStatusBadge.className = `badge badge-${variant}`;
}

function showLoadError(message) {
  dom.loadErrorMessage.textContent = message;
  dom.loadErrorPanel.hidden = false;
  setDbStatus("Error de carga", "error");
}

function hideLoadError() {
  dom.loadErrorPanel.hidden = true;
}

function installDialogLightDismissFallback() {
  if ("closedBy" in HTMLDialogElement.prototype) return;

  const outside = (event, dialog) => {
    const rect = dialog.getBoundingClientRect();
    return (
      event.clientX < rect.left ||
      event.clientX > rect.right ||
      event.clientY < rect.top ||
      event.clientY > rect.bottom
    );
  };

  for (const dialog of document.querySelectorAll('dialog[closedby="any"]')) {
    let pressedOutside = false;
    dialog.addEventListener("pointerdown", (event) => {
      pressedOutside = outside(event, dialog);
    });
    dialog.addEventListener("pointerup", (event) => {
      if (pressedOutside && outside(event, dialog)) {
        dialog.close();
      }
      pressedOutside = false;
    });
  }
}

async function fetchJsonOptional(url) {
  const response = await fetch(url, { cache: "no-cache" });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status} al cargar ${url}`);
  }
  return response.json();
}

function applyCorpusMeta(meta) {
  state.meta = meta;
  const version = meta?.corpus_version || "sin fecha";
  dom.versionBadge.textContent = `Versión oficial: ${version}`;

  if (meta?.official_language_notice && dom.officialNotice) {
    dom.officialNotice.textContent = `(${meta.official_language_notice})`;
  }

  const langs = Array.isArray(meta?.available_languages) && meta.available_languages.length
    ? meta.available_languages
    : ["en"];
  const defaultLang = meta?.default_language && langs.includes(meta.default_language)
    ? meta.default_language
    : langs[0];

  dom.languageSelect.replaceChildren();
  if (langs.length > 1) {
    const allOpt = document.createElement("option");
    allOpt.value = "all";
    allOpt.textContent = LANGUAGE_LABELS.all;
    allOpt.selected = true;
    dom.languageSelect.appendChild(allOpt);
    state.activeLanguage = "all";
  } else {
    state.activeLanguage = defaultLang;
  }

  for (const code of langs) {
    const opt = document.createElement("option");
    opt.value = code;
    opt.textContent = LANGUAGE_LABELS[code] || code;
    if (langs.length === 1 && code === defaultLang) opt.selected = true;
    dom.languageSelect.appendChild(opt);
  }

  if (langs.includes("es") && dom.languageNoticeBanner) {
    dom.languageNoticeBanner.innerHTML =
      "<strong>Idioma oficial y traducciones:</strong> " +
      "El texto vinculante de World Archery está en <strong>inglés (<code>en</code>)</strong> " +
      "(prevalece en caso de discrepancia), y en <strong>español (<code>es</code>)</strong> se " +
      "incluyen las interpretaciones traducidas y la <strong>Normativa RFETA</strong> propia de " +
      "<code>federarco.es</code>.";
  }

  renderCorpusOverview(meta?.counts_by_category || null);
}

function renderCorpusOverview(countsByCategory) {
  dom.corpusOverview.replaceChildren();
  if (!countsByCategory || typeof countsByCategory !== "object") {
    dom.corpusOverview.hidden = true;
    return;
  }

  const entries = Object.entries(countsByCategory).filter(([, count]) => Number(count) > 0);
  if (!entries.length) {
    dom.corpusOverview.hidden = true;
    return;
  }

  for (const [category, count] of entries) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "overview-chip";
    btn.textContent = `${formatCategory(category)}: ${count} doc.`;
    btn.addEventListener("click", () => {
      dom.categoryFilter.value = category;
      runSearch();
    });
    dom.corpusOverview.appendChild(btn);
  }
  dom.corpusOverview.hidden = false;
}

async function loadGlossary() {
  try {
    const raw = await fetchJsonOptional("./glossary.json");
    state.glossary = Object.entries(raw)
      .filter(([, values]) => Array.isArray(values) && values.length > 0)
      .sort(([a], [b]) => b.length - a.length);
  } catch (err) {
    console.warn("No se pudo cargar glossary.json:", err);
    state.glossary = [];
  }
}

async function importSqliteModule() {
  let lastError = null;
  for (const url of SQLITE_ESM_URLS) {
    try {
      const mod = await import(url);
      const initFn = mod.default || mod.sqlite3InitModule;
      if (typeof initFn !== "function") {
        throw new Error(`El módulo ${url} no exporta sqlite3InitModule`);
      }
      const sqlite3 = await initFn({
        locateFile: (file) =>
          url.includes("jsdelivr.net") ? `${SQLITE_WASM_LOCATE_BASE}${file}` : file,
      });
      return sqlite3;
    } catch (err) {
      lastError = err;
    }
  }
  throw lastError || new Error("No se pudo inicializar @sqlite.org/sqlite-wasm");
}

async function loadDatabase(sqlite3) {
  const response = await fetch("./data/warules.db", { cache: "no-cache" });
  if (!response.ok) {
    throw new Error(
      `No se encontró ./data/warules.db (HTTP ${response.status}). Ejecuta "warules-mcp export-web" o despliega mediante GitHub Actions.`,
    );
  }
  const buffer = await response.arrayBuffer();
  if (!buffer || buffer.byteLength === 0) {
    throw new Error("El archivo ./data/warules.db está vacío.");
  }

  const bytes = new Uint8Array(buffer);
  const db = new sqlite3.oo1.DB();
  const pMem = sqlite3.wasm.allocFromTypedArray(bytes);
  const flags =
    sqlite3.capi.SQLITE_DESERIALIZE_FREEONCLOSE |
    sqlite3.capi.SQLITE_DESERIALIZE_READONLY;

  const rc = sqlite3.capi.sqlite3_deserialize(
    db.pointer,
    "main",
    pMem,
    bytes.byteLength,
    bytes.byteLength,
    flags,
  );
  if (rc !== 0) {
    sqlite3.wasm.dealloc(pMem);
    db.close();
    throw new Error(`Error al deserializar warules.db en SQLite WASM (rc=${rc}).`);
  }
  db.checkRc(rc);
  return db;
}

function hydrateMetaFromDbIfMissing(db) {
  if (state.meta) return;
  try {
    const rows = db.exec({
      sql: "SELECT key, value FROM metadata",
      rowMode: "object",
      returnValue: "resultRows",
    });
    const raw = Object.fromEntries(rows.map((r) => [r.key, r.value]));
    const countRows = db.exec({
      sql: "SELECT category, COUNT(*) AS cnt FROM documents GROUP BY category ORDER BY category",
      rowMode: "object",
      returnValue: "resultRows",
    });
    const counts = Object.fromEntries(countRows.map((r) => [r.category, Number(r.cnt)]));
    applyCorpusMeta({
      corpus_version: raw.corpus_version || null,
      default_language: raw.default_language || "en",
      available_languages: JSON.parse(raw.available_languages || '["en"]'),
      official_language_notice:
        "World Archery binding rules in v1 are indexed in English ('en').",
      counts_by_category: counts,
    });
  } catch (err) {
    console.warn("No se pudo leer metadata desde SQLite:", err);
  }
}

function queryRows(sql, bind = []) {
  if (!state.db) return [];
  return state.db.exec({
    sql,
    bind,
    rowMode: "object",
    returnValue: "resultRows",
  });
}

function quoteFtsTerm(term) {
  const escaped = term.replace(/"/g, '""').trim();
  return `"${escaped}"`;
}

function buildFtsMatchQuery(rawQuery) {
  const tokens = rawQuery.match(FTS_TOKEN_RE) || [];
  const normalizedText = tokens.map((t) => t.toLowerCase()).join(" ");

  const terms = [];
  const seen = new Set();
  const expandedNotes = [];

  for (const tok of tokens) {
    const lower = tok.toLowerCase();
    if (!seen.has(lower)) {
      seen.add(lower);
      terms.push(quoteFtsTerm(tok));
    }
  }

  for (const [esPhrase, enEquivalents] of state.glossary) {
    const pattern = new RegExp(
      `(?:^|[^\\p{L}\\p{N}_])${escapeRegExp(esPhrase)}(?:$|[^\\p{L}\\p{N}_])`,
      "iu",
    );
    if (pattern.test(normalizedText)) {
      expandedNotes.push(`${esPhrase} → ${enEquivalents.join(", ")}`);
      for (const eq of enEquivalents) {
        const eqLower = eq.toLowerCase();
        if (!seen.has(eqLower)) {
          seen.add(eqLower);
          terms.push(quoteFtsTerm(eq));
        }
      }
    }
  }

  const highlightTerms = [];
  const hlSeen = new Set();
  for (const tok of tokens) {
    const low = tok.toLowerCase();
    if (low.length >= 2 && !hlSeen.has(low)) {
      hlSeen.add(low);
      highlightTerms.push(tok);
    }
  }
  for (const [esPhrase, enEquivalents] of state.glossary) {
    const pattern = new RegExp(
      `(?:^|[^\\p{L}\\p{N}_])${escapeRegExp(esPhrase)}(?:$|[^\\p{L}\\p{N}_])`,
      "iu",
    );
    if (pattern.test(normalizedText)) {
      for (const eq of enEquivalents) {
        const low = eq.toLowerCase();
        if (low.length >= 2 && !hlSeen.has(low)) {
          hlSeen.add(low);
          highlightTerms.push(eq);
        }
      }
    }
  }
  highlightTerms.sort((a, b) => b.length - a.length);

  return {
    ftsQuery: terms.length ? terms.join(" OR ") : null,
    expandedNotes,
    highlightTerms,
  };
}

function extractStructuralHints(query, explicitBook) {
  let book = explicitBook || null;
  if (!book) {
    const bookMatch = query.match(BOOK_QUERY_RE);
    if (bookMatch) {
      book = bookMatch[1];
    }
  }
  const refs = [];
  const seen = new Set();
  for (const match of query.matchAll(ARTICLE_QUERY_RE)) {
    if (!seen.has(match[1])) {
      seen.add(match[1]);
      refs.push(match[1]);
    }
  }
  return { book, articleRefs: refs };
}

function buildStatusClause(statusMode, category, alias = "s") {
  if (statusMode === "active") {
    if (category === "rulebook_diff") {
      return {
        sql: `${alias}.status IN ('active', 'reference')`,
        params: [],
        note: "Diferencias entre versiones usan estado reference.",
      };
    }
    return { sql: `${alias}.status = ?`, params: ["active"], note: null };
  }
  if (statusMode === "active_historical_inactive") {
    return {
      sql: `${alias}.status IN ('active', 'historical', 'inactive')`,
      params: [],
      note: null,
    };
  }
  if (statusMode === "all") {
    return { sql: "1=1", params: [], note: null };
  }
  return { sql: `${alias}.status = ?`, params: [statusMode], note: null };
}

function buildLanguageClause(language, alias = "s") {
  if (!language || language === "all") {
    return { sql: "1=1", params: [] };
  }
  return { sql: `${alias}.language = ?`, params: [language] };
}

function countLinkedInterpretations(articleRef, book, language) {
  if (!articleRef) return 0;
  const langFilter = buildLanguageClause(language, "cs");
  const rows = queryRows(
    `
    SELECT COUNT(DISTINCT cr.source_section_id) AS cnt
    FROM cross_references cr
    JOIN sections cs ON cs.section_id = cr.source_section_id
    JOIN documents d ON d.doc_id = cs.doc_id
    WHERE cs.category = 'interpretation'
      AND cs.status = 'active'
      AND d.status = 'active'
      AND ${langFilter.sql}
      AND (cr.target_article_ref = ? OR cr.target_article_ref LIKE ? || '.%')
      AND (
        ? IS NULL
        OR cr.target_book = ?
        OR (
          cr.target_book IS NULL
          AND (d.book IS NULL OR d.book = ?)
          AND NOT EXISTS (
            SELECT 1 FROM cross_references cr2
            WHERE cr2.source_section_id = cs.section_id
              AND cr2.target_book IS NOT NULL
              AND cr2.target_book != ?
          )
          AND (
            SELECT COUNT(*) FROM cross_references cr3
            WHERE cr3.source_section_id = cs.section_id
          ) <= 25
        )
      )
    `,
    [
      ...langFilter.params,
      articleRef,
      articleRef,
      book || null,
      book || null,
      book || null,
      book || null,
    ],
  );
  return rows.length ? Number(rows[0].cnt) : 0;
}

function searchSections({ query, book, category, statusMode, language, limit = 25 }) {
  const trimmed = query.trim();
  const statusInfo = buildStatusClause(statusMode, category, "s");
  const langFilter = buildLanguageClause(language, "s");
  const excludeCategories =
    statusMode === "active" && !category ? ["rulebook_diff", "form"] : [];

  // Browse mode when query is empty but at least one filter is active
  if (!trimmed) {
    if (!book && !category && statusMode === "active" && (language === "en" || language === "all")) {
      return { mode: "idle", results: [], expandedNotes: [], highlightTerms: [], statusNote: null };
    }
    const clauses = [langFilter.sql, statusInfo.sql];
    const params = [...langFilter.params, ...statusInfo.params];
    if (book) {
      clauses.push("s.book = ?");
      params.push(book);
    }
    if (category) {
      clauses.push("s.category = ?");
      params.push(category);
    } else if (excludeCategories.length) {
      clauses.push(`s.category NOT IN (${excludeCategories.map(() => "?").join(", ")})`);
      params.push(...excludeCategories);
    }
    const rows = queryRows(
      `
      SELECT s.section_id, s.doc_id, s.language, s.book, s.chapter, s.article_ref,
             s.title, s.body, s.category, s.status, d.version_date,
             s.page_start, s.page_end, d.source_url, d.title AS doc_title
      FROM sections s
      JOIN documents d ON d.doc_id = s.doc_id
      WHERE ${clauses.join(" AND ")}
      ORDER BY CASE WHEN s.category = 'rulebook' THEN 0 ELSE 1 END,
               s.book, s.order_index
      LIMIT ?
      `,
      [...params, limit],
    );
    return {
      mode: "browse",
      results: rows.map((row) => ({
        ...row,
        score: null,
        linked_interpretations_count: countLinkedInterpretations(
          row.article_ref,
          row.book,
          language,
        ),
      })),
      expandedNotes: [],
      highlightTerms: [],
      statusNote: statusInfo.note,
    };
  }

  // Layer 1: structural exact/prefix lookup on detected article references
  const { book: hintBook, articleRefs } = extractStructuralHints(trimmed, book);
  const exactIds = [];
  if (articleRefs.length) {
    const clauses = [langFilter.sql, statusInfo.sql];
    const params = [...langFilter.params, ...statusInfo.params];
    if (hintBook) {
      clauses.push("s.book = ?");
      params.push(hintBook);
    }
    if (category) {
      clauses.push("s.category = ?");
      params.push(category);
    } else if (excludeCategories.length) {
      clauses.push(`s.category NOT IN (${excludeCategories.map(() => "?").join(", ")})`);
      params.push(...excludeCategories);
    }
    const refClauses = [];
    for (const ref of articleRefs) {
      refClauses.push("(s.article_ref = ? OR s.article_ref LIKE ? || '.%')");
      params.push(ref, ref);
    }
    const exactRows = queryRows(
      `
      SELECT s.section_id
      FROM sections s
      WHERE ${clauses.join(" AND ")} AND (${refClauses.join(" OR ")})
      ORDER BY CASE WHEN s.category = 'rulebook' THEN 0 ELSE 1 END, s.order_index
      LIMIT ?
      `,
      [...params, limit],
    );
    for (const r of exactRows) exactIds.push(r.section_id);
  }

  // Layer 2: FTS5 BM25 search with ES-EN glossary expansion
  const { ftsQuery, expandedNotes, highlightTerms } = buildFtsMatchQuery(trimmed);
  const finalScores = new Map();
  if (ftsQuery) {
    const ftsClauses = ["sections_fts MATCH ?", langFilter.sql, statusInfo.sql];
    const ftsParams = [ftsQuery, ...langFilter.params, ...statusInfo.params];
    if (book) {
      ftsClauses.push("s.book = ?");
      ftsParams.push(book);
    }
    if (category) {
      ftsClauses.push("s.category = ?");
      ftsParams.push(category);
    } else if (excludeCategories.length) {
      ftsClauses.push(`s.category NOT IN (${excludeCategories.map(() => "?").join(", ")})`);
      ftsParams.push(...excludeCategories);
    }

    try {
      const ftsRows = queryRows(
        `
        SELECT s.section_id, bm25(sections_fts, 0.0, 5.0, 3.0, 1.0) AS rank_score
        FROM sections_fts
        JOIN sections s ON s.section_id = sections_fts.section_id
        WHERE ${ftsClauses.join(" AND ")}
        ORDER BY rank_score ASC
        LIMIT ?
        `,
        [...ftsParams, Math.max(limit * 4, 40)],
      );
      for (const row of ftsRows) {
        finalScores.set(row.section_id, -Number(row.rank_score));
      }
    } catch (err) {
      console.warn("Error en consulta FTS5:", err);
    }
  }

  if (exactIds.length) {
    const maxScore = Math.max(0, ...finalScores.values());
    exactIds.forEach((sid, idx) => {
      const boosted = maxScore + 10.0 - idx * 0.01;
      finalScores.set(sid, Math.max(finalScores.get(sid) ?? 0, boosted));
    });
  }

  const orderedIds = [...finalScores.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, limit)
    .map(([sid]) => sid);

  if (!orderedIds.length) {
    return {
      mode: "search",
      results: [],
      expandedNotes,
      highlightTerms,
      statusNote: statusInfo.note,
    };
  }

  const placeholders = orderedIds.map(() => "?").join(", ");
  const detailRows = queryRows(
    `
    SELECT s.section_id, s.doc_id, s.language, s.book, s.chapter, s.article_ref,
           s.title, s.body, s.category, s.status, d.version_date,
           s.page_start, s.page_end, d.source_url, d.title AS doc_title
    FROM sections s
    JOIN documents d ON d.doc_id = s.doc_id
    WHERE s.section_id IN (${placeholders})
    `,
    orderedIds,
  );
  const rowMap = new Map(detailRows.map((r) => [r.section_id, r]));

  const results = [];
  for (const sid of orderedIds) {
    const row = rowMap.get(sid);
    if (!row) continue;
    if (
      statusMode === "active" &&
      !category &&
      (row.status !== "active" || row.category === "rulebook_diff" || row.category === "form")
    ) {
      continue;
    }
    results.push({
      ...row,
      score: finalScores.get(sid) ?? 0,
      linked_interpretations_count: countLinkedInterpretations(
        row.article_ref,
        row.book,
        language,
      ),
    });
  }

  return {
    mode: "search",
    results,
    expandedNotes,
    highlightTerms,
    statusNote: statusInfo.note,
  };
}

function cleanPdfDisplayText(rawText) {
  const rawLines = String(rawText || "")
    .replace(/\r\n?/g, "\n")
    .split("\n");
  const normalized = [];
  for (let idx = 0; idx < rawLines.length; idx += 1) {
    const trimmed = rawLines[idx].trim();
    if (!trimmed) {
      normalized.push("");
      continue;
    }
    if (/^(?:[\uE000-\uF8FF•▪▫■□◦‣●*\-·]+)$/.test(trimmed)) {
      let nextIdx = idx + 1;
      while (nextIdx < rawLines.length && !rawLines[nextIdx].trim()) {
        nextIdx += 1;
      }
      if (nextIdx < rawLines.length) {
        normalized.push(`- ${rawLines[nextIdx].trim()}`);
        idx = nextIdx;
        continue;
      }
    }
    const bulletReplaced = trimmed.replace(/^(?:[\uE000-\uF8FF•▪▫■□◦‣●]+\s*|·\s+)/, "- ");
    normalized.push(bulletReplaced.replace(/[\uE000-\uF8FF]+/g, "").trim());
  }
  return normalized.join("\n");
}

function truncateSnippet(text, maxChars = 320) {
  const clean = cleanPdfDisplayText(text)
    .replace(/\|(?:\s*:?-{3,}:?\s*\|)+/g, " ")
    .replace(/\|/g, " ")
    .replace(/^-\s+/gm, "• ")
    .replace(/\s+/g, " ")
    .trim();
  if (clean.length <= maxChars) return clean;
  return `${clean.slice(0, maxChars - 1).trimEnd()}…`;
}

function transformOutsideHtmlTags(html, transformFn) {
  return html
    .split(/(<[^>]+>)/g)
    .map((part) => (part.startsWith("<") && part.endsWith(">") ? part : transformFn(part)))
    .join("");
}

function highlightOutsideHtmlTags(html, terms) {
  const valid = (terms || []).filter((t) => t && t.length >= 2);
  if (!valid.length) return html;
  const pattern = new RegExp(`(${valid.map(escapeRegExp).join("|")})`, "gi");
  return transformOutsideHtmlTags(html, (chunk) =>
    chunk.replace(pattern, '<mark class="search-hl">$1</mark>'),
  );
}

function createBadge(text, className = "badge") {
  const span = document.createElement("span");
  span.className = className;
  span.textContent = text;
  return span;
}

function renderResults(payload) {
  dom.resultsList.replaceChildren();

  if (payload.expandedNotes.length) {
    dom.glossaryHint.textContent = `Expansión ES↔EN aplicada: ${payload.expandedNotes.join(" · ")}`;
    dom.glossaryHint.hidden = false;
  } else {
    dom.glossaryHint.hidden = true;
  }

  if (payload.mode === "idle") {
    dom.resultsSummary.textContent =
      "Introduce un término, artículo o selecciona un filtro para consultar el reglamento.";
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.innerHTML =
      "Prueba con un número de artículo (<code>11.1.2</code>), una referencia (<code>Book 5.1, 3.2</code>) o una palabra en español (<code>arco desnudo</code>, <code>flecha rebotada</code>).";
    dom.resultsList.appendChild(empty);
    return;
  }

  const total = payload.results.length;
  const noteSuffix = payload.statusNote ? ` (${payload.statusNote})` : "";
  dom.resultsSummary.textContent = `${total} ${total === 1 ? "resultado" : "resultados"}${noteSuffix}`;

  if (!total) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent =
      "No se encontraron coincidencias con los filtros actuales. Prueba con otro término en español o inglés, o amplía el filtro de vigencia.";
    dom.resultsList.appendChild(empty);
    return;
  }

  for (const item of payload.results) {
    const card = document.createElement("article");
    card.className = "result-card";

    const top = document.createElement("div");
    top.className = "result-card-top";

    const badges = document.createElement("div");
    badges.className = "badge-row";
    badges.appendChild(createBadge(formatCategory(item.category), "badge badge-info"));
    if (item.language) {
      badges.appendChild(
        createBadge(String(item.language).toUpperCase(), `badge badge-lang-${item.language}`),
      );
    }
    if (item.book) badges.appendChild(createBadge(`Book ${item.book}`));
    if (item.article_ref) badges.appendChild(createBadge(`Art. ${item.article_ref}`));
    badges.appendChild(createBadge(item.status, `badge badge-status-${item.status}`));
    if (item.linked_interpretations_count > 0) {
      badges.appendChild(
        createBadge(
          `${item.linked_interpretations_count} interp. vigente${item.linked_interpretations_count === 1 ? "" : "s"}`,
          "badge badge-ready",
        ),
      );
    }

    top.appendChild(badges);

    const title = document.createElement("h3");
    title.className = "result-title";
    const titleStr = item.article_ref ? `${item.article_ref} — ${item.title}` : item.title;
    title.innerHTML = highlightOutsideHtmlTags(escapeHtml(titleStr), payload.highlightTerms);

    const snippet = document.createElement("p");
    snippet.className = "result-snippet";
    snippet.innerHTML = highlightOutsideHtmlTags(
      escapeHtml(truncateSnippet(item.body)),
      payload.highlightTerms,
    );

    const footer = document.createElement("div");
    footer.className = "result-footer";

    const metaText = document.createElement("span");
    const pageRange =
      item.page_start === item.page_end
        ? `p. ${item.page_start}`
        : `pp. ${item.page_start}–${item.page_end}`;
    const ver = item.version_date ? ` · ${item.version_date}` : "";
    metaText.textContent = `${item.doc_title || item.doc_id} · ${pageRange}${ver}`;

    const actions = document.createElement("div");
    actions.className = "result-actions";

    const detailBtn = document.createElement("button");
    detailBtn.type = "button";
    detailBtn.className = "btn btn-primary";
    detailBtn.textContent = "Ver texto completo";
    detailBtn.addEventListener("click", () => openSectionDetail(item.section_id));
    actions.appendChild(detailBtn);

    const safePdf = safeExternalUrl(item.source_url);
    if (safePdf) {
      const pdfLink = document.createElement("a");
      pdfLink.className = "btn btn-ghost";
      pdfLink.href = safePdf;
      pdfLink.target = "_blank";
      pdfLink.rel = "noopener noreferrer";
      pdfLink.textContent = "PDF oficial";
      actions.appendChild(pdfLink);
    }

    footer.append(metaText, actions);
    card.append(top, title, snippet, footer);
    dom.resultsList.appendChild(card);
  }
}

/* Safe Rich-Text Markdown + Table + Callout renderer (escapes HTML first) */
const REF_BANNER_LINE_RE =
  /^(?:(?:Book|Libro)\s*(?:5\.1|[1-7])|(?:Chapter|Cap[ií]tulo|Cap\.?|Appendix|Ap[eé]ndice|App\.?)\s*\d+|Art(?:icle|[ií]culo|\.|[º°])?\s*\d+(?:\.\d+)+|Art[ií]culos\s+concernidos)/i;
const RULING_HEAD_RE =
  /^(Response(?:\s+as\s+approved[^:]*)?|Decision|Answer|Interpretation(?:\s+of[^:]*)?|Conclusion|Ruling|Respuesta(?:\s+aprobada[^:]*)?|Decisi[oó]n|Resoluci[oó]n|Interpretaci[oó]n(?:\s+de[^:]*)?|Conclusi[oó]n|Texto\s+de\s+la\s+Interpretaci[oó]n)\s*:\s*(.*)$/i;
const SUB_ARTICLE_START_RE = /^(\d+(?:\.\d+){1,4}\.?)(?=\s|$)/;
const INLINE_REF_RE =
  /(?:(?:Book|Libro)\s*(5\.1|[1-7])(?:\s*[,;\-]?\s*(?:Chapter|Cap[ií]tulo|Cap\.?|Appendix|Ap[eé]ndice|App\.?)\s+\d+)?\s*,\s*)?(?:Art(?:icle|[ií]culo|\.|[º°])?|Rule|Regla)\s+(\d+(?:\.\d+){1,4})\.?/gi;
const ABBREV_END_RE = /(?:etc|e\.g|i\.e|Art|No|Fig|vs|v|Ch|Sec)\.$|,$/i;
const SENTENCE_END_RE = /[.!?:”"’']$/;

function linkifyInlineReferences(html) {
  return transformOutsideHtmlTags(html, (chunk) =>
    chunk.replace(INLINE_REF_RE, (fullMatch, bookGroup, artRef) => {
      const cleanArt = String(artRef || "").replace(/\.+$/, "");
      if (!cleanArt) return fullMatch;
      const bookAttr = bookGroup ? ` data-ref-book="${escapeHtml(bookGroup)}"` : "";
      return `<button type="button" class="inline-ref-link" data-ref-article="${escapeHtml(cleanArt)}"${bookAttr}>${fullMatch}</button>`;
    }),
  );
}

function renderInlineMarkdown(escapedText, highlightTerms = []) {
  let out = escapedText;
  // Inline code
  out = out.replace(/`([^`]+)`/g, "<code>$1</code>");
  // Bold
  out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  // Italic
  out = out.replace(/(^|[^*])\*([^*]+)\*(?!\*)/g, "$1<em>$2</em>");
  // Safe links [label](https://...)
  out = out.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_m, label, url) => {
    const safe = safeExternalUrl(url.replace(/&amp;/g, "&"));
    if (!safe) return label;
    return `<a href="${escapeHtml(safe)}" target="_blank" rel="noopener noreferrer">${label}</a>`;
  });
  // Quoted rule excerpts (“...” or "...") >= 12 chars
  out = out.replace(/“([^”]{12,})”/g, '<q class="rule-quote">“$1”</q>');
  out = out.replace(/&quot;([^&]{12,})&quot;/g, '<q class="rule-quote">“$1”</q>');
  // Clickable article references
  out = linkifyInlineReferences(out);
  // Highlight search terms safely
  if (highlightTerms.length) {
    out = highlightOutsideHtmlTags(out, highlightTerms);
  }
  return out;
}

function renderParagraphHtml(text, highlightTerms = []) {
  let escaped = escapeHtml(text);
  let prefixBadge = "";
  const subMatch = escaped.match(SUB_ARTICLE_START_RE);
  if (subMatch) {
    prefixBadge = `<span class="article-num-badge">${subMatch[1]}</span> `;
    escaped = escaped.slice(subMatch[0].length).trimStart();
  }
  return `<p>${prefixBadge}${renderInlineMarkdown(escaped, highlightTerms)}</p>`;
}

function splitTableCells(line) {
  const trimmed = line.trim();
  const stripped = trimmed.replace(/^\|/, "").replace(/\|$/, "");
  return stripped.split("|").map((cell) => cell.trim());
}

function isTableSeparatorLine(line) {
  const cells = splitTableCells(line);
  return (
    cells.length > 0 &&
    cells.every((cell) => /^:?-{3,}:?$/.test(cell))
  );
}

function isBulletLine(trimmed) {
  return /^[-*+]\s+/.test(trimmed);
}

function isOrderedLine(trimmed) {
  return /^\d+\.\s+/.test(trimmed);
}

function isBlockBoundary(lines, idx) {
  const current = lines[idx].trim();
  if (!current) return true;
  if (
    current.startsWith("```") ||
    /^#{1,6}\s+/.test(current) ||
    current.startsWith(">") ||
    isBulletLine(current) ||
    isOrderedLine(current) ||
    RULING_HEAD_RE.test(current) ||
    SUB_ARTICLE_START_RE.test(current) ||
    (current.includes("|") && idx + 1 < lines.length && isTableSeparatorLine(lines[idx + 1]))
  ) {
    return true;
  }
  return false;
}

function shouldBreakParagraphAfter(lineText) {
  const trimmed = lineText.trim();
  if (!trimmed) return true;
  if (ABBREV_END_RE.test(trimmed)) return false;
  return SENTENCE_END_RE.test(trimmed);
}

function renderMarkdownSafe(markdownText, highlightTerms = []) {
  const lines = cleanPdfDisplayText(markdownText).split("\n");
  const blocks = [];
  let i = 0;

  // Optional leading normative reference banner in Interpretations / Bylaws
  const refLines = [];
  let scan = 0;
  while (scan < lines.length && scan < 6) {
    const t = lines[scan].trim();
    if (!t) {
      if (refLines.length) break;
      scan += 1;
      continue;
    }
    if (REF_BANNER_LINE_RE.test(t) && t.length <= 120) {
      refLines.push(t);
      scan += 1;
    } else {
      break;
    }
  }
  if (refLines.length > 0 && scan < lines.length) {
    const joinedRefs = refLines.join(" ");
    blocks.push(
      `<div class="ref-banner"><span class="ref-banner-label">Referencias citadas</span><p>${renderInlineMarkdown(escapeHtml(joinedRefs), highlightTerms)}</p></div>`,
    );
    i = scan;
  }

  let inRulingCallout = false;
  const closeRulingIfOpen = () => {
    if (inRulingCallout) {
      blocks.push("</div></section>");
      inRulingCallout = false;
    }
  };

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    // Ruling / Decision callout start (supports 1- or 2-line wrapped headers)
    let rulingMatch = trimmed.match(RULING_HEAD_RE);
    let rulingConsumedLines = 1;
    if (
      !rulingMatch &&
      /^(?:Response|Decision|Answer|Interpretation|Conclusion|Ruling|Respuesta|Decisi[oó]n|Resoluci[oó]n|Interpretaci[oó]n|Conclusi[oó]n|Texto)\b/i.test(
        trimmed,
      ) &&
      i + 1 < lines.length &&
      lines[i + 1].trim()
    ) {
      const twoLine = `${trimmed} ${lines[i + 1].trim()}`;
      const twoMatch = twoLine.match(RULING_HEAD_RE);
      if (twoMatch) {
        rulingMatch = twoMatch;
        rulingConsumedLines = 2;
      }
    }
    if (rulingMatch) {
      closeRulingIfOpen();
      const headLabel = rulingMatch[1].trim();
      const inlineRest = rulingMatch[2].trim();
      blocks.push(
        `<section class="ruling-callout"><div class="ruling-callout-head">${escapeHtml(headLabel)}</div><div class="ruling-callout-body">`,
      );
      inRulingCallout = true;
      if (inlineRest) {
        blocks.push(renderParagraphHtml(inlineRest, highlightTerms));
      }
      i += rulingConsumedLines;
      continue;
    }

    // Fenced code block
    if (trimmed.startsWith("```")) {
      const codeLines = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(escapeHtml(lines[i]));
        i += 1;
      }
      i += 1;
      blocks.push(`<pre><code>${codeLines.join("\n")}</code></pre>`);
      continue;
    }

    // Headings
    const headingMatch = trimmed.match(/^(#{1,6})\s+(.+)$/);
    if (headingMatch) {
      closeRulingIfOpen();
      const level = Math.min(headingMatch[1].length + 2, 6);
      blocks.push(
        `<h${level}>${renderInlineMarkdown(escapeHtml(headingMatch[2]), highlightTerms)}</h${level}>`,
      );
      i += 1;
      continue;
    }

    // Markdown Table
    if (
      trimmed.includes("|") &&
      i + 1 < lines.length &&
      lines[i + 1].includes("|") &&
      isTableSeparatorLine(lines[i + 1])
    ) {
      const headers = splitTableCells(line);
      i += 2;
      const bodyRows = [];
      while (i < lines.length && lines[i].trim().includes("|") && lines[i].trim() !== "") {
        bodyRows.push(splitTableCells(lines[i]));
        i += 1;
      }
      const theadHtml = `<thead><tr>${headers
        .map((h) => `<th scope="col">${renderInlineMarkdown(escapeHtml(h), highlightTerms)}</th>`)
        .join("")}</tr></thead>`;
      const tbodyHtml = `<tbody>${bodyRows
        .map(
          (row) =>
            `<tr>${headers
              .map((h, colIdx) => {
                const cellVal = row[colIdx] ?? "";
                return `<td data-label="${escapeHtml(h)}">${renderInlineMarkdown(escapeHtml(cellVal), highlightTerms)}</td>`;
              })
              .join("")}</tr>`,
        )
        .join("")}</tbody>`;
      blocks.push(
        `<div tabindex="0" role="region" aria-label="Tabla de normativa" class="table-wrapper"><table>${theadHtml}${tbodyHtml}</table></div>`,
      );
      continue;
    }

    // Blockquote
    if (trimmed.startsWith(">")) {
      const quoteLines = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ""));
        i += 1;
      }
      blocks.push(
        `<blockquote><p>${renderInlineMarkdown(escapeHtml(quoteLines.join(" ")), highlightTerms)}</p></blockquote>`,
      );
      continue;
    }

    // Unordered list (with smart PDF continuation merging)
    if (isBulletLine(trimmed)) {
      const items = [];
      while (i < lines.length && isBulletLine(lines[i].trim())) {
        let itemText = lines[i].trim().replace(/^[-*+]\s+/, "");
        let lastLine = itemText;
        i += 1;
        while (
          i < lines.length &&
          !isBlockBoundary(lines, i) &&
          (!shouldBreakParagraphAfter(lastLine) || /^[a-z(]/.test(lines[i].trim()))
        ) {
          const cont = lines[i].trim();
          itemText = `${itemText} ${cont}`;
          lastLine = cont;
          i += 1;
        }
        items.push(`<li>${renderInlineMarkdown(escapeHtml(itemText), highlightTerms)}</li>`);
      }
      blocks.push(`<ul class="rich-list">${items.join("")}</ul>`);
      continue;
    }

    // Ordered list (with continuation merging)
    if (isOrderedLine(trimmed)) {
      const items = [];
      while (i < lines.length && isOrderedLine(lines[i].trim())) {
        let itemText = lines[i].trim().replace(/^\d+\.\s+/, "");
        let lastLine = itemText;
        i += 1;
        while (
          i < lines.length &&
          !isBlockBoundary(lines, i) &&
          (!shouldBreakParagraphAfter(lastLine) || /^[a-z(]/.test(lines[i].trim()))
        ) {
          const cont = lines[i].trim();
          itemText = `${itemText} ${cont}`;
          lastLine = cont;
          i += 1;
        }
        items.push(`<li>${renderInlineMarkdown(escapeHtml(itemText), highlightTerms)}</li>`);
      }
      blocks.push(`<ol class="rich-list">${items.join("")}</ol>`);
      continue;
    }

    // Smart PDF Paragraph Reflow
    const paraParts = [];
    while (i < lines.length) {
      const current = lines[i].trim();
      if (!current) {
        i += 1;
        break;
      }
      if (paraParts.length > 0 && isBlockBoundary(lines, i)) {
        break;
      }
      paraParts.push(current);
      i += 1;
      if (shouldBreakParagraphAfter(current)) {
        break;
      }
    }
    if (paraParts.length) {
      blocks.push(renderParagraphHtml(paraParts.join(" "), highlightTerms));
    }
  }

  closeRulingIfOpen();
  return blocks.join("\n");
}

function fetchLinkedInterpretationsAndBylaws(articleRef, book, language) {
  if (!articleRef) return [];
  const langFilter = buildLanguageClause(language, "cs");
  return queryRows(
    `
    SELECT DISTINCT
        cs.section_id,
        cs.doc_id,
        cs.language,
        cs.category,
        cs.title,
        d.title AS doc_title,
        cs.article_ref,
        cs.body,
        d.version_date,
        cs.page_start,
        cs.page_end,
        d.source_url,
        cr.relation_type,
        CASE WHEN cr.target_book = ? THEN 0 ELSE 1 END AS book_rank
    FROM cross_references cr
    JOIN sections cs ON cs.section_id = cr.source_section_id
    JOIN documents d ON d.doc_id = cs.doc_id
    WHERE cs.status = 'active'
      AND d.status = 'active'
      AND ${langFilter.sql}
      AND cs.category IN ('interpretation', 'bylaw')
      AND (cr.target_article_ref = ? OR cr.target_article_ref LIKE ? || '.%')
      AND (
        ? IS NULL
        OR cr.target_book = ?
        OR (
          cr.target_book IS NULL
          AND (d.book IS NULL OR d.book = ?)
          AND NOT EXISTS (
            SELECT 1 FROM cross_references cr2
            WHERE cr2.source_section_id = cs.section_id
              AND cr2.target_book IS NOT NULL
              AND cr2.target_book != ?
          )
          AND (
            SELECT COUNT(*) FROM cross_references cr3
            WHERE cr3.source_section_id = cs.section_id
          ) <= 25
        )
      )
    ORDER BY book_rank, d.version_date DESC, cs.doc_id, cs.order_index
    LIMIT 15
    `,
    [
      book || null,
      ...langFilter.params,
      articleRef,
      articleRef,
      book || null,
      book || null,
      book || null,
      book || null,
    ],
  );
}

function fetchTargetSectionsForSource(sourceSectionId, language) {
  const refs = queryRows(
    `
    SELECT DISTINCT target_article_ref, target_book, relation_type
    FROM cross_references
    WHERE source_section_id = ?
    ORDER BY target_book, target_article_ref
    `,
    [sourceSectionId],
  );
  if (!refs.length) return [];

  const matched = [];
  const seen = new Set();
  for (const ref of refs) {
    const rows = queryRows(
      `
      SELECT s.section_id, s.language, s.book, s.article_ref, s.title, s.category, s.status
      FROM sections s
      WHERE s.language IN (?, 'en')
        AND s.status = 'active'
        AND s.category = 'rulebook'
        AND s.article_ref = ?
        AND (? IS NULL OR s.book = ?)
      ORDER BY CASE WHEN s.language = ? THEN 0 ELSE 1 END,
               CASE WHEN s.title LIKE '%....%' THEN 1 ELSE 0 END,
               length(s.body) DESC,
               s.order_index
      LIMIT 3
      `,
      [language, ref.target_article_ref, ref.target_book || null, ref.target_book || null, language],
    );
    if (rows.length) {
      for (const r of rows) {
        if (!seen.has(r.section_id)) {
          seen.add(r.section_id);
          matched.push({ ...r, relation_type: ref.relation_type });
        }
      }
    } else {
      matched.push({
        section_id: null,
        book: ref.target_book,
        article_ref: ref.target_article_ref,
        title: "Referencia citada",
        category: "rulebook",
        status: "reference",
        relation_type: ref.relation_type,
      });
    }
  }
  return matched;
}

function openSectionDetail(sectionId) {
  const rows = queryRows(
    `
    SELECT s.section_id, s.doc_id, s.language, s.category, s.status,
           s.book, s.chapter, s.article_ref, s.title, s.body,
           s.page_start, s.page_end, d.title AS doc_title,
           d.version_date, d.source_url
    FROM sections s
    JOIN documents d ON d.doc_id = s.doc_id
    WHERE s.section_id = ?
    LIMIT 1
    `,
    [sectionId],
  );
  if (!rows.length) return;
  const sec = rows[0];

  dom.detailBadges.replaceChildren(
    createBadge(formatCategory(sec.category), "badge badge-info"),
    ...(sec.language
      ? [createBadge(String(sec.language).toUpperCase(), `badge badge-lang-${sec.language}`)]
      : []),
    ...(sec.book ? [createBadge(`Book ${sec.book}`)] : []),
    ...(sec.article_ref ? [createBadge(`Art. ${sec.article_ref}`)] : []),
    createBadge(sec.status, `badge badge-status-${sec.status}`),
  );

  dom.detailTitle.textContent = sec.article_ref
    ? `${sec.article_ref} — ${sec.title}`
    : sec.title;

  const pageText =
    sec.page_start === sec.page_end
      ? `Página ${sec.page_start}`
      : `Páginas ${sec.page_start}–${sec.page_end}`;

  const metaParts = [
    `Documento: ${sec.doc_title || sec.doc_id}`,
    pageText,
    ...(sec.chapter ? [`Capítulo: ${sec.chapter}`] : []),
    ...(sec.version_date ? [`Fecha versión: ${sec.version_date}`] : []),
    `Idioma: ${sec.language}`,
  ];
  dom.detailMeta.replaceChildren(
    ...metaParts.map((txt) => {
      const span = document.createElement("span");
      span.textContent = txt;
      return span;
    }),
  );

  dom.detailBody.innerHTML = renderMarkdownSafe(sec.body, state.lastHighlightTerms);

  const safePdf = safeExternalUrl(sec.source_url);
  if (safePdf) {
    dom.detailPdfLink.href = safePdf;
    dom.detailPdfLink.textContent = `Abrir PDF oficial (${pageText})`;
    dom.detailPdfLink.hidden = false;
  } else {
    dom.detailPdfLink.hidden = true;
  }

  // Direct child sections (if any)
  dom.detailChildrenList.replaceChildren();
  if (sec.article_ref) {
    const childRows = queryRows(
      `
      SELECT section_id, article_ref, title, page_start, page_end
      FROM sections
      WHERE doc_id = ?
        AND language = ?
        AND article_ref LIKE ? || '.%'
      ORDER BY order_index
      LIMIT 20
      `,
      [sec.doc_id, sec.language, sec.article_ref],
    );
    if (childRows.length) {
      for (const child of childRows) {
        const card = document.createElement("div");
        card.className = "related-card";
        const row = document.createElement("div");
        row.className = "related-card-header";
        const label = document.createElement("strong");
        label.textContent = `${child.article_ref} — ${child.title}`;
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-ghost";
        btn.textContent = "Abrir";
        btn.addEventListener("click", () => openSectionDetail(child.section_id));
        row.append(label, btn);
        card.appendChild(row);
        dom.detailChildrenList.appendChild(card);
      }
      dom.detailChildrenSection.hidden = false;
    } else {
      dom.detailChildrenSection.hidden = true;
    }
  } else {
    dom.detailChildrenSection.hidden = true;
  }

  // Linked Interpretations & Bylaws
  dom.detailRelatedList.replaceChildren();
  const linkedLang = state.activeLanguage === "all" ? "all" : sec.language;
  const linkedItems = fetchLinkedInterpretationsAndBylaws(
    sec.article_ref,
    sec.book,
    linkedLang,
  ).filter((item) => item.section_id !== sec.section_id);

  if (linkedItems.length) {
    for (const item of linkedItems) {
      const card = document.createElement("div");
      card.className = "related-card";

      const head = document.createElement("div");
      head.className = "related-card-header";

      const left = document.createElement("div");
      left.className = "badge-row";
      left.appendChild(createBadge(formatCategory(item.category), "badge badge-info"));
      if (item.language) {
        left.appendChild(
          createBadge(String(item.language).toUpperCase(), `badge badge-lang-${item.language}`),
        );
      }
      if (item.version_date) left.appendChild(createBadge(item.version_date));
      left.appendChild(createBadge(item.relation_type));

      const openBtn = document.createElement("button");
      openBtn.type = "button";
      openBtn.className = "btn btn-secondary";
      openBtn.textContent = "Consultar";
      openBtn.addEventListener("click", () => openSectionDetail(item.section_id));

      head.append(left, openBtn);

      const title = document.createElement("strong");
      title.textContent = item.title || item.doc_title;

      const excerpt = document.createElement("p");
      excerpt.textContent = truncateSnippet(item.body, 220);

      card.append(head, title, excerpt);
      dom.detailRelatedList.appendChild(card);
    }
  } else {
    const none = document.createElement("p");
    none.className = "results-summary";
    none.textContent = sec.article_ref
      ? "No hay interpretaciones ni bylaws vigentes vinculados directamente a este artículo."
      : "Esta sección no tiene un número de artículo estructurado para enlazar referencias cruzadas.";
    dom.detailRelatedList.appendChild(none);
  }

  // Outgoing target articles (useful when viewing an Interpretation or Bylaw)
  dom.detailTargetsList.replaceChildren();
  const targetItems = fetchTargetSectionsForSource(sec.section_id, sec.language);
  if (targetItems.length) {
    for (const tgt of targetItems) {
      const card = document.createElement("div");
      card.className = "related-card";
      const head = document.createElement("div");
      head.className = "related-card-header";

      const label = document.createElement("strong");
      const bookPrefix = tgt.book ? `Book ${tgt.book}, ` : "";
      label.textContent = `${bookPrefix}Art. ${tgt.article_ref} — ${tgt.title}`;

      head.appendChild(label);
      if (tgt.section_id) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-ghost";
        btn.textContent = "Abrir artículo";
        btn.addEventListener("click", () => openSectionDetail(tgt.section_id));
        head.appendChild(btn);
      }
      card.appendChild(head);
      dom.detailTargetsList.appendChild(card);
    }
    dom.detailTargetsSection.hidden = false;
  } else {
    dom.detailTargetsSection.hidden = true;
  }

  if (!dom.detailDialog.open) {
    dom.detailDialog.showModal();
  }
  dom.detailDialog.scrollTop = 0;
}

function runSearch() {
  if (!state.db) return;
  const payload = searchSections({
    query: dom.searchInput.value,
    book: dom.bookFilter.value || null,
    category: dom.categoryFilter.value || null,
    statusMode: dom.statusFilter.value || "active",
    language: state.activeLanguage,
  });
  state.lastHighlightTerms = payload.highlightTerms || [];
  renderResults(payload);
}

function scheduleSearch() {
  dom.clearSearchBtn.hidden = dom.searchInput.value.length === 0;
  window.clearTimeout(state.debounceTimer);
  state.debounceTimer = window.setTimeout(runSearch, 160);
}

async function initApp() {
  hideLoadError();
  setDbStatus("Cargando metadatos y WASM…", "loading");

  try {
    const [metaResult] = await Promise.allSettled([
      fetchJsonOptional("./data/corpus-meta.json"),
      loadGlossary(),
    ]);

    if (metaResult.status === "fulfilled") {
      applyCorpusMeta(metaResult.value);
    }

    setDbStatus("Descargando warules.db…", "loading");
    const sqlite3 = await importSqliteModule();
    state.sqlite3 = sqlite3;

    const db = await loadDatabase(sqlite3);
    state.db = db;
    hydrateMetaFromDbIfMissing(db);

    const [{ cnt }] = queryRows("SELECT COUNT(*) AS cnt FROM sections");
    setDbStatus(`Listo (${cnt} secciones)`, "ready");
    runSearch();
  } catch (err) {
    console.error("Error inicializando buscador warules-mcp:", err);
    const offlineHint = !navigator.onLine
      ? "Parece que no tienes conexión para descargar el motor SQLite WebAssembly desde la CDN."
      : "Comprueba tu conexión, si algún bloqueador impide cargar @sqlite.org/sqlite-wasm desde CDN, o si ./data/warules.db existe.";
    showLoadError(`${err?.message || err} ${offlineHint}`);
  }
}

function setupEventListeners() {
  installDialogLightDismissFallback();

  dom.searchForm.addEventListener("submit", (event) => {
    event.preventDefault();
    window.clearTimeout(state.debounceTimer);
    runSearch();
  });

  dom.searchInput.addEventListener("input", scheduleSearch);
  dom.searchInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && event.isComposing) {
      event.preventDefault();
    }
  });

  dom.clearSearchBtn.addEventListener("click", () => {
    dom.searchInput.value = "";
    dom.clearSearchBtn.hidden = true;
    dom.searchInput.focus();
    runSearch();
  });

  for (const chip of document.querySelectorAll(".chip[data-query]")) {
    chip.addEventListener("click", () => {
      dom.searchInput.value = chip.dataset.query || "";
      dom.clearSearchBtn.hidden = false;
      runSearch();
    });
  }

  dom.bookFilter.addEventListener("change", runSearch);
  dom.categoryFilter.addEventListener("change", runSearch);
  dom.statusFilter.addEventListener("change", runSearch);
  dom.languageSelect.addEventListener("change", () => {
    state.activeLanguage = dom.languageSelect.value || "en";
    runSearch();
  });

  dom.resetFiltersBtn.addEventListener("click", () => {
    dom.searchInput.value = "";
    dom.clearSearchBtn.hidden = true;
    dom.bookFilter.value = "";
    dom.categoryFilter.value = "";
    dom.statusFilter.value = "active";
    runSearch();
  });

  dom.retryLoadBtn.addEventListener("click", initApp);

  dom.detailCloseBtn.addEventListener("click", () => dom.detailDialog.close());
  dom.detailBody.addEventListener("click", (event) => {
    const btn = event.target.closest(".inline-ref-link[data-ref-article]");
    if (!btn) return;
    const art = btn.dataset.refArticle;
    const book = btn.dataset.refBook || null;
    if (!art) return;
    const preferredLang = state.activeLanguage === "all" ? "en" : state.activeLanguage;
    const matched = queryRows(
      `
      SELECT section_id
      FROM sections
      WHERE language IN (?, 'en')
        AND status = 'active'
        AND category = 'rulebook'
        AND (article_ref = ? OR article_ref LIKE ? || '.%')
        AND (? IS NULL OR book = ?)
      ORDER BY CASE WHEN language = ? THEN 0 ELSE 1 END,
               CASE WHEN title LIKE '%....%' THEN 1 ELSE 0 END,
               LENGTH(body) DESC,
               LENGTH(article_ref),
               order_index
      LIMIT 1
      `,
      [preferredLang, art, art, book, book, preferredLang],
    );
    if (matched.length) {
      openSectionDetail(matched[0].section_id);
      return;
    }
    dom.detailDialog.close();
    dom.searchInput.value = book ? `Book ${book}, ${art}` : art;
    dom.clearSearchBtn.hidden = false;
    runSearch();
  });
  dom.openMcpBtn.addEventListener("click", () => dom.mcpDialog.showModal());
  dom.mcpCloseBtn.addEventListener("click", () => dom.mcpDialog.close());

  for (const btn of document.querySelectorAll(".copy-btn[data-copy-target]")) {
    btn.addEventListener("click", async () => {
      const target = document.getElementById(btn.dataset.copyTarget);
      if (!target) return;
      try {
        await navigator.clipboard.writeText(target.textContent || "");
        const prev = btn.textContent;
        btn.textContent = "¡Copiado!";
        window.setTimeout(() => {
          btn.textContent = prev;
        }, 1600);
      } catch {
        btn.textContent = "Copia manual";
      }
    });
  }
}

setupEventListeners();
initApp();
