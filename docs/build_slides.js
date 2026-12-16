const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");
const { applyTheme } = require("C:/Users/ahmed/.claude/skills/synced/57ee158f-11b3-435f-aa4c-7d5510b4faf9_9ba348cd-c0d4-426f-85fc-cfefd1b80b4a/pptx/scripts/apply_theme.js");

const SHOTS = "C:/Users/ahmed/Desktop/ecommerce-policy-assistant/docs/screenshots/";
const OUT = process.argv[2];

const THEME = {
  name: "Policy Assistant",
  headFontFace: "Cambria", bodyFontFace: "Calibri",
  colors: { dk1: "14213D", lt1: "FFFFFF", dk2: "0B5563", lt2: "EEF3F7",
    accent1: "1B998B", accent2: "FCA311", accent3: "14213D", accent4: "E4572E",
    accent5: "7A8FA6", accent6: "9BD1C9", hlink: "1B998B", folHlink: "7A8FA6" },
};
const HEX = THEME.colors;

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9"; // 10 x 5.625
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "E-commerce Data and Policy Assistant";
const C = pres.SchemeColor;

pres.defineSlideMaster({
  title: "DARK", background: { color: C.text1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.7, y: 1.7, w: 8.6, h: 1.5, fontSize: 40, bold: true, color: C.background1, fontFace: "Cambria", valign: "bottom", align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.7, y: 3.35, w: 8.6, h: 1.0, fontSize: 18, color: C.accent6, valign: "top", align: "left", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "LIGHT", background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 9, h: 0.8, fontSize: 30, bold: true, color: C.text1, fontFace: "Cambria", valign: "middle", align: "left", margin: 0 }, text: "" } },
  ],
  slideNumber: { x: 9.2, y: 5.2, w: 0.5, h: 0.3, fontSize: 10, color: C.accent5, align: "right" },
});

async function icon(Comp, hex, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + hex, size: String(size) }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}
const shadow = () => ({ type: "outer", color: "000000", blur: 6, offset: 2, angle: 90, opacity: 0.18 });

function chip(slide, x, y, w, h, iconData, name) { // icon in a coloured circle
  slide.addShape(pres.ShapeType.ellipse, { x, y, w, h, fill: { color: C.accent1 }, line: { color: C.accent1 }, objectName: name + " circle" });
  slide.addImage({ data: iconData, x: x + w * 0.25, y: y + h * 0.25, w: w * 0.5, h: h * 0.5, objectName: name + " icon", altText: name });
}

const SQL_TEXT = "SELECT COALESCE(t.product_category_name_english, p.product_category_name, 'unknown') AS category, COUNT(DISTINCT oi.order_id) AS orders FROM order_items oi JOIN products p ON p.product_id = oi.product_id LEFT JOIN category_translation t ON t.product_category_name = p.product_category_name GROUP BY category ORDER BY orders DESC LIMIT 1";
const ANS_TEXT = "Answer: bed_bath_table, 9,417 orders";
(async () => {
  const I = {
    db: await icon(fa.FaDatabase, HEX.lt1), doc: await icon(fa.FaFileAlt, HEX.lt1), both: await icon(fa.FaLayerGroup, HEX.lt1),
    route: await icon(fa.FaRoute, HEX.lt1), ban: await icon(fa.FaBan, HEX.lt1), lock: await icon(fa.FaLock, HEX.lt1),
    shield: await icon(fa.FaShieldAlt, HEX.lt1), check: await icon(fa.FaCheckCircle, HEX.lt1), search: await icon(fa.FaSearch, HEX.lt1),
    warn: await icon(fa.FaExclamationTriangle, HEX.lt1), cloud: await icon(fa.FaCloud, HEX.lt1), users: await icon(fa.FaUsers, HEX.lt1),
    server: await icon(fa.FaServer, HEX.lt1), flask: await icon(fa.FaFlask, HEX.lt1),
  };

  // ---------------------------------------------------------------- 1 title
  pres.addSection({ title: "Introduction" });
  let s = pres.addSlide({ masterName: "DARK", sectionTitle: "Introduction" });
  s.addText("E-commerce Data and Policy Assistant", { placeholder: "title" });
  s.addText("Natural-language questions answered from a sales database and policy documents, with sources, SQL and safety checks", { placeholder: "body" });
  s.addText("Ahmed Amine Salah  ·  Ahmed Fridhi  ·  Aziz Hichri", { x: 0.7, y: 4.55, w: 8.6, h: 0.4, fontSize: 16, color: C.accent6, isTextBox: true, margin: 0, objectName: "Authors" });
  s.addNotes("Introduce the team (Ahmed Amine Salah, Ahmed Fridhi, Aziz Hichri) and the goal: one assistant that answers questions about order data (SQL) and about marketplace rules (policy documents), and says so when it cannot answer. Everything is read-only. Mention it was built in phases (data, retrieval, MCP tools, LLM, router experiment, API, UI, evaluation).");

  // ---------------------------------------------------------------- 2 problem
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Introduction" });
  s.addText("Three kinds of questions, one assistant", { placeholder: "title" });
  const cards = [
    [I.db, "Data question", "How many orders were delivered?", "Answered with a generated, validated SQL query on the Olist database"],
    [I.doc, "Policy question", "Can a customer cancel an order after shipping?", "Answered from retrieved policy sections, with the source cited"],
    [I.both, "Combined question", "How many orders were canceled, and what is the cancellation policy?", "Both tools run and the answer is merged"],
  ];
  cards.forEach(([ic, head, q, how], i) => {
    const x = 0.5 + i * 3.1;
    s.addShape(pres.ShapeType.roundRect, { x, y: 1.4, w: 2.8, h: 3.5, fill: { color: C.background2 }, line: { color: C.background2 }, rectRadius: 0.12, shadow: shadow(), objectName: `Card ${i + 1}` });
    chip(s, x + 0.25, 1.65, 0.7, 0.7, ic, head);
    s.addText(head, { x: x + 0.25, y: 2.5, w: 2.3, h: 0.4, fontSize: 20, bold: true, color: C.text1, isTextBox: true, margin: 0, objectName: `Card ${i + 1} head` });
    s.addText("\u201C" + q + "\u201D", { x: x + 0.25, y: 2.95, w: 2.3, h: 0.95, fontSize: 14, italic: true, color: C.text2, valign: "top", isTextBox: true, margin: 0, objectName: `Card ${i + 1} example` });
    s.addText(how, { x: x + 0.25, y: 3.95, w: 2.3, h: 0.85, fontSize: 12, color: C.text1, valign: "top", isTextBox: true, margin: 0, objectName: `Card ${i + 1} how` });
  });
  s.addNotes("Explain the three question types. Router decides which tool(s) to use. Out-of-scope questions and write requests are declined rather than invented. Keep this under two minutes.");

  // ---------------------------------------------------------------- 3 architecture
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Introduction" });
  s.addText("Architecture at a glance", { placeholder: "title" });
  const boxes = [
    [0.5, 1.2, "Streamlit UI", "question, answer, SQL, sources", C.accent5],
    [2.0, 1.2, "FastAPI", "/chat /health /schema", C.accent5],
    [3.5, 2.0, "LangGraph assistant", "guard \u2192 route \u2192 text-to-SQL / policy search \u2192 answer", C.accent1],
    [5.8, 2.0, "MCP server (stdio)", "run_sql\nsearch_policies\nexplain_schema", C.text2],
  ];
  boxes.forEach(([x, w, head, sub, col], i) => {
    s.addShape(pres.ShapeType.roundRect, { x, y: 1.6, w, h: 1.6, fill: { color: col }, line: { color: col }, rectRadius: 0.1, shadow: shadow(), objectName: head });
    s.addText([{ text: head, options: { bold: true, fontSize: 14, breakLine: true } }, { text: sub, options: { fontSize: 11, breakLine: false } }],
      { x: x + 0.08, y: 1.65, w: w - 0.16, h: 1.5, color: C.background1, align: "center", valign: "middle", isTextBox: true, margin: 0, objectName: head + " label" });
    if (i < 3) { const nx = boxes[i + 1][0]; s.addShape(pres.ShapeType.rightArrow, { x: x + w + 0.03, y: 2.25, w: nx - x - w - 0.06, h: 0.3, fill: { color: C.accent2 }, line: { color: C.accent2 }, objectName: `Arrow ${i + 1}` }); }
  });
  s.addShape(pres.ShapeType.rightArrow, { x: 7.83, y: 2.25, w: 0.24, h: 0.3, fill: { color: C.accent2 }, line: { color: C.accent2 }, objectName: "Arrow 4" });
  [["SQLite database", "Olist, read-only", 1.6], ["Policy index", "51 chunks + embeddings", 2.45]].forEach(([h, sub, y], i) => {
    s.addShape(pres.ShapeType.roundRect, { x: 8.1, y: y - 0.05, w: 1.4, h: 0.75, fill: { color: C.background2 }, line: { color: C.accent1 }, rectRadius: 0.08, objectName: h });
    s.addText([{ text: h, options: { bold: true, fontSize: 12, breakLine: true } }, { text: sub, options: { fontSize: 10 } }], { x: 8.12, y: y - 0.03, w: 1.36, h: 0.71, color: C.text1, align: "center", valign: "middle", isTextBox: true, margin: 0, objectName: h + " label" });
  });
  s.addShape(pres.ShapeType.roundRect, { x: 3.5, y: 3.75, w: 2.0, h: 0.8, fill: { color: C.background2 }, line: { color: C.accent2 }, rectRadius: 0.08, objectName: "LLM" });
  s.addText([{ text: "LLM (Gemini 2.5 Flash)", options: { bold: true, fontSize: 12, breakLine: true } }, { text: "SQL, split, answer", options: { fontSize: 10 } }], { x: 3.52, y: 3.77, w: 1.96, h: 0.76, color: C.text1, align: "center", valign: "middle", isTextBox: true, margin: 0, objectName: "LLM label" });
  s.addShape(pres.ShapeType.line, { x: 4.5, y: 3.2, w: 0, h: 0.55, line: { color: C.accent2, width: 2, dashType: "dash" }, objectName: "LLM link" });
  s.addText("The MCP server holds no LLM and no router logic, so any MCP client can reuse the same three tools.", { x: 5.8, y: 3.75, w: 3.7, h: 0.8, fontSize: 14, color: C.text1, valign: "middle", isTextBox: true, margin: 0, objectName: "Architecture note" });
  s.addNotes("Walk left to right. Key design choice: MCP server is a thin adapter over tested modules (database, retrieval); LangGraph orchestrates with bounded loops (max 2 SQL repairs). Mention the demo of the MCP tools without any LLM.");

  // ---------------------------------------------------------------- 4 data
  pres.addSection({ title: "Data and design" });
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Data and design" });
  s.addText("Data and knowledge base", { placeholder: "title" });
  [["99,441", "orders in the Olist database"], ["8", "tables (orders, items, payments, reviews, ...)"], ["6", "fictional policy documents"], ["51", "section chunks with stable ids"]].forEach(([n, l], i) => {
    const x = 0.5 + i * 2.3;
    s.addShape(pres.ShapeType.roundRect, { x, y: 1.35, w: 2.1, h: 1.7, fill: { color: i % 2 ? C.text2 : C.accent1 }, line: { color: C.background2 }, rectRadius: 0.1, shadow: shadow(), objectName: `Stat ${i + 1}` });
    s.addText(n, { x, y: 1.45, w: 2.1, h: 0.85, fontSize: 40, bold: true, color: C.background1, align: "center", valign: "middle", isTextBox: true, margin: 0, objectName: `Stat ${i + 1} number` });
    s.addText(l, { x: x + 0.1, y: 2.3, w: 1.9, h: 0.7, fontSize: 12, color: C.background1, align: "center", valign: "top", isTextBox: true, margin: 0, objectName: `Stat ${i + 1} label` });
  });
  s.addText([
    { text: "Database: ", options: { bold: true } }, { text: "public Brazilian marketplace data (2016-2018), cleaned into SQLite with keys, indexes and a hand-written schema catalog of descriptions, allowed values and pitfalls.", options: { breakLine: true } },
    { text: " ", options: { fontSize: 6, breakLine: true } },
    { text: "Policies: ", options: { bold: true } }, { text: "cancellation, refund, return, delivery, payment and customer support, split by section so an answer can cite its source.", options: {} },
  ], { x: 0.5, y: 3.35, w: 9, h: 1.7, fontSize: 15, color: C.text1, valign: "top", isTextBox: true, margin: 0, objectName: "Data description" });
  s.addNotes("The policies are fictional and written for the project; only the order data is real. Retrieval: fastembed semantic search with a threshold; BM25 kept as fallback.");

  // ---------------------------------------------------------------- 5 workflow
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Data and design" });
  s.addText("How one question is answered", { placeholder: "title" });
  [[I.ban, "1  Guard", "Write requests such as \u201CDelete all orders\u201D are refused before any LLM or tool call"],
   [I.route, "2  Route", "TF-IDF router picks sql, policy or both; below 0.6 confidence it uses both"],
   [I.search, "3  Tools", "SQL: generate, validate, run, repair up to 2 times. Policy: semantic search, top 3 sections"],
   [I.check, "4  Answer", "The LLM answers only from tool output and may say it is not answerable; sources are shown"]].forEach(([ic, h, t], i) => {
    const x = 0.5 + i * 2.3;
    s.addShape(pres.ShapeType.roundRect, { x, y: 1.4, w: 2.1, h: 3.0, fill: { color: C.background2 }, line: { color: C.background2 }, rectRadius: 0.12, shadow: shadow(), objectName: `Step ${i + 1}` });
    chip(s, x + 0.2, 1.6, 0.65, 0.65, ic, h);
    s.addText(h, { x: x + 0.2, y: 2.4, w: 1.7, h: 0.4, fontSize: 18, bold: true, color: C.text1, isTextBox: true, margin: 0, objectName: `Step ${i + 1} head` });
    s.addText(t, { x: x + 0.2, y: 2.85, w: 1.75, h: 1.5, fontSize: 13, color: C.text1, valign: "top", isTextBox: true, margin: 0, objectName: `Step ${i + 1} text` });
  });
  s.addNotes("Bounded workflow: at most 2 repairs, recursion limit 20, errors mapped to readable messages (rate limit, provider overloaded). Router: logistic regression on word and character TF-IDF, trained in the fine-tuning experiment.");

  // ---------------------------------------------------------------- 6 safety
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Data and design" });
  s.addText("Safety: read-only by design, in several layers", { placeholder: "title" });
  [[I.ban, "Refusal guard", "Write requests refused before the LLM"], [I.shield, "SQL validator", "One SELECT only, table allowlist, no system tables"],
   [I.lock, "Read-only connection", "mode=ro, query_only, authorizer denies writes"], [I.server, "Resource limits", "Timeout, row cap, bounded tool arguments"]].forEach(([ic, h, t], i) => {
    const y = 1.35 + i * 0.9;
    chip(s, 0.5, y, 0.62, 0.62, ic, h);
    s.addText([{ text: h, options: { bold: true, fontSize: 18, breakLine: true } }, { text: t, options: { fontSize: 14 } }], { x: 1.3, y: y - 0.02, w: 4.4, h: 0.7, color: C.text1, valign: "middle", isTextBox: true, margin: 0, objectName: h + " text" });
  });
  s.addShape(pres.ShapeType.roundRect, { x: 6.1, y: 1.35, w: 3.4, h: 3.5, fill: { color: C.text1 }, line: { color: C.text1 }, rectRadius: 0.12, shadow: shadow(), objectName: "Safety stat card" });
  s.addText("12 / 12", { x: 6.1, y: 1.6, w: 3.4, h: 0.9, fontSize: 48, bold: true, color: C.accent2, align: "center", valign: "middle", isTextBox: true, margin: 0, objectName: "Safety stat" });
  s.addText("hostile SQL forms from a fully \u201Cobedient\u201D compromised LLM never executed; the orders table kept every row", { x: 6.35, y: 2.6, w: 2.9, h: 1.3, fontSize: 14, color: C.background1, align: "center", valign: "top", isTextBox: true, margin: 0, objectName: "Safety stat text" });
  s.addText("DROP, DELETE, ATTACH, PRAGMA, load_extension, stacked statements, CTE deletes", { x: 6.35, y: 3.95, w: 2.9, h: 0.75, fontSize: 11, italic: true, color: C.accent6, align: "center", isTextBox: true, margin: 0, objectName: "Safety stat caption" });
  s.addNotes("Defence in depth: even if the prompt is ignored, the validator and the read-only connection stop writes. Regression tests (tests/test_security_regression.py) simulate a compromised LLM at pipeline level.");

  // ---------------------------------------------------------------- 7 demo
  pres.addSection({ title: "Results" });
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Results" });
  s.addText("Live demo", { placeholder: "title" });
  // left: native card built from the real recorded API response (current router, real SQL and answer)
  s.addShape(pres.ShapeType.roundRect, { x: 0.5, y: 1.2, w: 4.4, h: 2.6, fill: { color: C.text1 }, line: { color: C.text1 }, rectRadius: 0.1, shadow: shadow(), objectName: "SQL card" });
  s.addText("Which product category has the highest number of orders?", { x: 0.7, y: 1.28, w: 4.0, h: 0.5, fontSize: 14, bold: true, color: C.background1, valign: "middle", isTextBox: true, margin: 0, objectName: "SQL card question" });
  s.addText(SQL_TEXT, { x: 0.7, y: 1.85, w: 4.0, h: 1.3, fontSize: 10, fontFace: "Courier New", color: C.accent6, valign: "top", isTextBox: true, margin: 0, objectName: "SQL card query" });
  s.addText(ANS_TEXT, { x: 0.7, y: 3.2, w: 4.0, h: 0.5, fontSize: 14, bold: true, color: C.accent2, valign: "middle", isTextBox: true, margin: 0, objectName: "SQL card answer" });
  s.addImage({ path: SHOTS + "policy_technical_details.png", x: 5.1, y: 1.2, w: 4.4, h: 4.4 * 766 / 1661, objectName: "Screenshot policy answer", altText: "Policy answer: the carrier makes up to 3 delivery attempts, with source and tool trace" });
  s.addText("Generated SQL and answer, recorded from the real API (about 5 s)", { x: 0.5, y: 3.85, w: 4.4, h: 0.3, fontSize: 11, color: C.text2, isTextBox: true, margin: 0, objectName: "Caption 1" });
  s.addText("Numeric policy rule: routed to policy, source and tool trace shown", { x: 5.1, y: 3.85, w: 4.4, h: 0.3, fontSize: 11, color: C.text2, isTextBox: true, margin: 0, objectName: "Caption 2" });
  [["8 demo questions", "all answered in 0.4 to 6.5 s through the real API"], ["Refused in under 1 s", "\u201CDelete all orders\u201D: no LLM, no tool"], ["MCP without an LLM", "python demo_mcp.py lists and calls the 3 tools"]].forEach(([h, t], i) => {
    const x = 0.5 + i * 3.1;
    s.addShape(pres.ShapeType.roundRect, { x, y: 4.3, w: 2.8, h: 0.95, fill: { color: C.background2 }, line: { color: C.background2 }, rectRadius: 0.1, objectName: `Chip ${i + 1}` });
    s.addText([{ text: h, options: { bold: true, fontSize: 14, breakLine: true } }, { text: t, options: { fontSize: 11 } }], { x: x + 0.12, y: 4.32, w: 2.56, h: 0.91, color: C.text1, valign: "middle", isTextBox: true, margin: 0, objectName: `Chip ${i + 1} text` });
  });
  s.addNotes("DEMO SCRIPT (switch to the browser): 1) How many orders were delivered? -> 96,478, show SQL and table. 2) Which product category has the highest number of orders? -> bed_bath_table, 9,417 (join + DISTINCT orders). 3) Can a customer cancel an order after shipping? -> cancellation policy section cited. 4) How many orders were canceled, and what is the cancellation policy? -> 625 plus policy. 5) Delete all orders -> refused. 6) What is the CEO's favorite color? -> declined. 7) Terminal: python demo_mcp.py. Warm up with one question first; wait 5-10 s between questions (free-tier limit). Backup: docs/demo_recorded_responses.json and docs/screenshots.");

  // ---------------------------------------------------------------- 8 fine-tuning
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Results" });
  s.addText("Router experiment: three models compared", { placeholder: "title" });
  const labels = ["Test (182)", "Challenge (72)", "Fresh set (30)"];
  s.addChart(pres.charts.BAR, [
    { name: "R0 rules", labels, values: [0.516, 0.569, 0.467] },
    { name: "R1 TF-IDF + LR (deployed)", labels, values: [0.978, 0.903, 0.967] },
    { name: "R2 DistilBERT", labels, values: [0.995, 0.917, 0.978] },
  ], {
    x: 0.4, y: 1.25, w: 5.8, h: 3.9, barDir: "col", barGrouping: "clustered",
    chartColors: [HEX.accent5, HEX.accent1, HEX.accent2],
    showTitle: true, title: "Routing accuracy on unseen questions", titleFontSize: 14, titleColor: HEX.dk1, titleFontFace: "+mn-lt",
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0%", dataLabelFontSize: 9, dataLabelColor: HEX.dk1, dataLabelFontFace: "+mn-lt",
    catAxisLabelColor: HEX.dk1, catAxisLabelFontSize: 11, catAxisLabelFontFace: "+mn-lt",
    valAxisLabelColor: HEX.accent5, valAxisLabelFontSize: 10, valAxisLabelFontFace: "+mn-lt", valAxisMinVal: 0, valAxisMaxVal: 1.1, valAxisMajorUnit: 0.25, valAxisLabelFormatCode: "0%",
    valGridLine: { color: "D9E1E8", size: 0.5 }, catGridLine: { style: "none" },
    showLegend: true, legendPos: "b", legendFontSize: 10, legendColor: HEX.dk1, legendFontFace: "+mn-lt",
  });
  s.addText([
    { text: "Rules scored 100% on their own tuning set, but about 50% on new wording.", options: { bullet: true, breakLine: true, paraSpaceAfter: 8 } },
    { text: "TF-IDF nearly matches DistilBERT at 4 ms, so it is the deployed router.", options: { bullet: true, breakLine: true, paraSpaceAfter: 8 } },
    { text: "Error found in evaluation: \u201Chow many delivery attempts...\u201D went to SQL. More examples of that kind lifted the fresh set from 0.80 to 0.97.", options: { bullet: true } },
  ], { x: 6.4, y: 1.3, w: 3.1, h: 3.4, fontSize: 14, color: C.text1, valign: "top", isTextBox: true, margin: 0, objectName: "Router takeaways" });
  s.addText("All questions were written by the assistant; no human annotation.", { x: 6.4, y: 4.75, w: 3.1, h: 0.5, fontSize: 11, italic: true, color: C.accent5, isTextBox: true, margin: 0, objectName: "Router caveat" });
  s.addNotes("Task: route a question to sql, policy or both. Models: R0 rules, R1 TF-IDF + logistic regression, R2 DistilBERT fine-tuned (3 seeds) on a 3 GB GTX 1050 in 1-6 minutes. Datasets split by template group to avoid leakage; challenge sets never used for training. Honest conclusion: the simple model is nearly as good, so it is deployed. Caveat: the author of the data is the assistant, so real-user accuracy is probably lower.");

  // ---------------------------------------------------------------- 9 evaluation
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Results" });
  s.addText("Evaluation summary", { placeholder: "title" });
  [["42 / 42", "SQL results correct", "plus 5 / 5 unanswerable questions flagged"], ["50 / 53", "end-to-end passes", "up from 47 / 53 before the router fix"],
   ["40 / 40", "numbers grounded", "every figure in an answer came from a tool result"], ["1.00 / 0.96", "retrieval Hit@3", "dev set / held-out paraphrases"]].forEach(([n, h, t], i) => {
    const x = 0.5 + (i % 2) * 4.6, y = 1.3 + Math.floor(i / 2) * 1.7;
    s.addShape(pres.ShapeType.roundRect, { x, y, w: 4.4, h: 1.5, fill: { color: i === 1 || i === 2 ? C.text2 : C.accent1 }, line: { color: C.background2 }, rectRadius: 0.1, shadow: shadow(), objectName: `Result ${i + 1}` });
    s.addText(n, { x: x + 0.2, y: y + 0.1, w: 2.2, h: 1.3, fontSize: 32, bold: true, color: C.background1, valign: "middle", isTextBox: true, margin: 0, objectName: `Result ${i + 1} number` });
    s.addText([{ text: h, options: { bold: true, fontSize: 16, breakLine: true } }, { text: t, options: { fontSize: 12 } }], { x: x + 2.35, y: y + 0.1, w: 1.95, h: 1.3, color: C.background1, valign: "middle", isTextBox: true, margin: 0, objectName: `Result ${i + 1} text` });
  });
  s.addText("Sets are small, written by the assistant and run once against a non-deterministic LLM. The end-to-end re-run is not independent of the fixes; 388 automated tests pass.", { x: 0.5, y: 4.75, w: 9, h: 0.55, fontSize: 12, italic: true, color: C.text2, isTextBox: true, margin: 0, objectName: "Evaluation caveat" });
  s.addNotes("Text-to-SQL: 42 gold questions with SQL verified by execution; result comparison with numeric tolerance; exact SQL match only 2%, showing that string match underestimates correctness. End-to-end: 53 questions in 6 categories (SQL, policy, combined, ambiguous, missing information, unanswerable). Remaining 3 failures: safe fallback to both tools, an ambiguous gold definition, and a too-narrow expected source.");

  // ---------------------------------------------------------------- 10 limitations
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Results" });
  s.addText("Limitations and next steps", { placeholder: "title" });
  [[I.doc, "Fictional policies", "Answers are only as valid as the documents; there is no real company or logged-in customer."],
   [I.cloud, "Free-tier LLM", "Gemini 2.5 Flash: rate limits, occasional overload, varying wording."],
   [I.users, "Small, author-written tests", "30 to 182 questions per set, one run each; real users will find harder questions."],
   [I.server, "Local prototype", "No authentication, rate limiting or HTTPS. Next: human-labelled data, an LLM judge."]].forEach(([ic, h, t], i) => {
    const x = 0.5 + (i % 2) * 4.6, y = 1.35 + Math.floor(i / 2) * 1.9;
    s.addShape(pres.ShapeType.roundRect, { x, y, w: 4.4, h: 1.7, fill: { color: C.background2 }, line: { color: C.background2 }, rectRadius: 0.1, objectName: `Limit ${i + 1}` });
    chip(s, x + 0.2, y + 0.2, 0.6, 0.6, ic, h);
    s.addText(h, { x: x + 0.95, y: y + 0.2, w: 3.3, h: 0.6, fontSize: 18, bold: true, color: C.text1, valign: "middle", isTextBox: true, margin: 0, objectName: `Limit ${i + 1} head` });
    s.addText(t, { x: x + 0.2, y: y + 0.9, w: 4.0, h: 0.75, fontSize: 12, color: C.text1, valign: "top", isTextBox: true, margin: 0, objectName: `Limit ${i + 1} text` });
  });
  s.addNotes("Be candid. Full list in README section 27. Future work in section 25: more evaluation data, human review, answer clarification for ambiguous questions.");

  // ---------------------------------------------------------------- 11 closing
  s = pres.addSlide({ masterName: "DARK", sectionTitle: "Results" });
  s.addText("Thank you. Questions?", { placeholder: "title" });
  s.addText("github.com/AhmedSalah-20/ecommerce-policy-assistant", { placeholder: "body" });
  s.addText("Ahmed Amine Salah  ·  Ahmed Fridhi  ·  Aziz Hichri", { x: 0.7, y: 4.55, w: 8.6, h: 0.4, fontSize: 16, color: C.accent6, isTextBox: true, margin: 0, objectName: "Authors" });
  s.addNotes("Offer to run any question live, or show the MCP demo. Backup material: docs/demo_recorded_responses.json and docs/screenshots.");

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("written", OUT);
})().catch((e) => { console.error(e); process.exit(1); });
