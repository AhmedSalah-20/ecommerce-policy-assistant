const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");
const applyTheme = process.env.APPLY_THEME ? require(process.env.APPLY_THEME).applyTheme : async () => {};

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
pres.title = "Assistant de données et de politiques e-commerce";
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
const ANS_TEXT = "Réponse : bed_bath_table, 9 417 commandes";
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
  s.addText("Assistant de données et de politiques e-commerce", { placeholder: "title" });
  s.addText("Des réponses aux questions en langage naturel à partir d’une base de ventes et de documents de politique, avec sources, SQL et contrôles de sécurité", { placeholder: "body" });
  s.addText("Ahmed Amine Salah  ·  Ahmed Fridhi  ·  Aziz Hichri", { x: 0.7, y: 4.55, w: 8.6, h: 0.4, fontSize: 16, color: C.accent6, isTextBox: true, margin: 0, objectName: "Authors" });
  s.addNotes("Présenter l’équipe (Ahmed Amine Salah, Ahmed Fridhi, Aziz Hichri) et l’objectif : un seul assistant qui répond aux questions sur les données de commandes (SQL) et sur les règles de la marketplace (documents de politique), et qui le dit quand il ne peut pas répondre. Tout est en lecture seule. Préciser que le projet a été construit par phases (données, recherche, outils MCP, LLM, expérience de routage, API, interface, évaluation).");

  // ---------------------------------------------------------------- 2 problem
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Introduction" });
  s.addText("Trois types de questions, un seul assistant", { placeholder: "title" });
  const cards = [
    [I.db, "Question de données", "How many orders were delivered?", "Requête SQL générée puis validée, exécutée sur la base Olist"],
    [I.doc, "Question de politique", "Can a customer cancel an order after shipping?", "Réponse tirée des sections retrouvées, avec la source citée"],
    [I.both, "Question combinée", "How many orders were canceled, and what is the cancellation policy?", "Les deux outils s’exécutent, puis les réponses sont fusionnées"],
  ];
  cards.forEach(([ic, head, q, how], i) => {
    const x = 0.5 + i * 3.1;
    s.addShape(pres.ShapeType.roundRect, { x, y: 1.4, w: 2.8, h: 3.5, fill: { color: C.background2 }, line: { color: C.background2 }, rectRadius: 0.12, shadow: shadow(), objectName: `Card ${i + 1}` });
    chip(s, x + 0.25, 1.65, 0.7, 0.7, ic, head);
    s.addText(head, { x: x + 0.25, y: 2.5, w: 2.3, h: 0.4, fontSize: 17, bold: true, color: C.text1, isTextBox: true, margin: 0, objectName: `Card ${i + 1} head` });
    s.addText("\u201C" + q + "\u201D", { x: x + 0.25, y: 2.95, w: 2.3, h: 0.95, fontSize: 14, italic: true, color: C.text2, valign: "top", isTextBox: true, margin: 0, objectName: `Card ${i + 1} example` });
    s.addText(how, { x: x + 0.25, y: 3.95, w: 2.3, h: 0.85, fontSize: 12, color: C.text1, valign: "top", isTextBox: true, margin: 0, objectName: `Card ${i + 1} how` });
  });
  s.addNotes("Expliquer les trois types de questions. Le routeur choisit le ou les outils. Les questions hors périmètre et les demandes d’écriture sont refusées, sans rien inventer. Moins de deux minutes.");

  // ---------------------------------------------------------------- 3 architecture
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Introduction" });
  s.addText("L’architecture en un coup d’œil", { placeholder: "title" });
  const boxes = [
    [0.5, 1.2, "UI Streamlit", "question, réponse, SQL, sources", C.accent5],
    [2.0, 1.2, "FastAPI", "/chat /health /schema", C.accent5],
    [3.5, 2.0, "Assistant LangGraph", "filtre → routage → texte vers SQL / recherche → réponse", C.accent1],
    [5.8, 2.0, "Serveur MCP (stdio)", "run_sql\nsearch_policies\nexplain_schema", C.text2],
  ];
  boxes.forEach(([x, w, head, sub, col], i) => {
    s.addShape(pres.ShapeType.roundRect, { x, y: 1.6, w, h: 1.6, fill: { color: col }, line: { color: col }, rectRadius: 0.1, shadow: shadow(), objectName: head });
    s.addText([{ text: head, options: { bold: true, fontSize: 14, breakLine: true } }, { text: sub, options: { fontSize: 11, breakLine: false } }],
      { x: x + 0.08, y: 1.65, w: w - 0.16, h: 1.5, color: C.background1, align: "center", valign: "middle", isTextBox: true, margin: 0, objectName: head + " label" });
    if (i < 3) { const nx = boxes[i + 1][0]; s.addShape(pres.ShapeType.rightArrow, { x: x + w + 0.03, y: 2.25, w: nx - x - w - 0.06, h: 0.3, fill: { color: C.accent2 }, line: { color: C.accent2 }, objectName: `Arrow ${i + 1}` }); }
  });
  s.addShape(pres.ShapeType.rightArrow, { x: 7.83, y: 2.25, w: 0.24, h: 0.3, fill: { color: C.accent2 }, line: { color: C.accent2 }, objectName: "Arrow 4" });
  [["Base SQLite", "Olist, lecture seule", 1.6], ["Index des règles", "51 sections + vecteurs", 2.45]].forEach(([h, sub, y], i) => {
    s.addShape(pres.ShapeType.roundRect, { x: 8.1, y: y - 0.05, w: 1.4, h: 0.75, fill: { color: C.background2 }, line: { color: C.accent1 }, rectRadius: 0.08, objectName: h });
    s.addText([{ text: h, options: { bold: true, fontSize: 12, breakLine: true } }, { text: sub, options: { fontSize: 10 } }], { x: 8.12, y: y - 0.03, w: 1.36, h: 0.71, color: C.text1, align: "center", valign: "middle", isTextBox: true, margin: 0, objectName: h + " label" });
  });
  s.addShape(pres.ShapeType.roundRect, { x: 3.5, y: 3.75, w: 2.0, h: 0.8, fill: { color: C.background2 }, line: { color: C.accent2 }, rectRadius: 0.08, objectName: "LLM" });
  s.addText([{ text: "LLM (Gemini 2.5 Flash)", options: { bold: true, fontSize: 12, breakLine: true } }, { text: "SQL, découpage, réponse", options: { fontSize: 10 } }], { x: 3.52, y: 3.77, w: 1.96, h: 0.76, color: C.text1, align: "center", valign: "middle", isTextBox: true, margin: 0, objectName: "LLM label" });
  s.addShape(pres.ShapeType.line, { x: 4.5, y: 3.2, w: 0, h: 0.55, line: { color: C.accent2, width: 2, dashType: "dash" }, objectName: "LLM link" });
  s.addText("Le serveur MCP ne contient ni LLM ni routage : tout client MCP peut réutiliser les trois mêmes outils.", { x: 5.8, y: 3.75, w: 3.7, h: 0.8, fontSize: 14, color: C.text1, valign: "middle", isTextBox: true, margin: 0, objectName: "Architecture note" });
  s.addNotes("Parcourir de gauche à droite. Choix clé : le serveur MCP est une fine couche au-dessus de modules testés (base de données, recherche) ; LangGraph orchestre avec des boucles bornées (2 corrections SQL au maximum). Mentionner la démo des outils MCP sans aucun LLM.");

  // ---------------------------------------------------------------- 4 data
  pres.addSection({ title: "Données et conception" });
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Données et conception" });
  s.addText("Données et base de connaissances", { placeholder: "title" });
  [["99 441", "commandes dans la base Olist"], ["8", "tables (commandes, articles, paiements, avis…)"], ["6", "documents de politique fictifs"], ["51", "sections avec identifiants stables"]].forEach(([n, l], i) => {
    const x = 0.5 + i * 2.3;
    s.addShape(pres.ShapeType.roundRect, { x, y: 1.35, w: 2.1, h: 1.7, fill: { color: i % 2 ? C.text2 : C.accent1 }, line: { color: C.background2 }, rectRadius: 0.1, shadow: shadow(), objectName: `Stat ${i + 1}` });
    s.addText(n, { x, y: 1.45, w: 2.1, h: 0.85, fontSize: 40, bold: true, color: C.background1, align: "center", valign: "middle", isTextBox: true, margin: 0, objectName: `Stat ${i + 1} number` });
    s.addText(l, { x: x + 0.1, y: 2.3, w: 1.9, h: 0.7, fontSize: 12, color: C.background1, align: "center", valign: "top", isTextBox: true, margin: 0, objectName: `Stat ${i + 1} label` });
  });
  s.addText([
    { text: "Base de données : ", options: { bold: true } }, { text: "données publiques d’une marketplace brésilienne (2016-2018), nettoyées dans SQLite avec clés, index et un catalogue du schéma rédigé à la main (descriptions, valeurs autorisées, pièges).", options: { breakLine: true } },
    { text: " ", options: { fontSize: 6, breakLine: true } },
    { text: "Politiques : ", options: { bold: true } }, { text: "annulation, remboursement, retour, livraison, paiement et service client, découpées par section pour que la réponse cite sa source.", options: {} },
  ], { x: 0.5, y: 3.35, w: 9, h: 1.7, fontSize: 15, color: C.text1, valign: "top", isTextBox: true, margin: 0, objectName: "Data description" });
  s.addNotes("Les politiques sont fictives, écrites pour le projet ; seules les données de commandes sont réelles. Recherche : recherche sémantique fastembed avec un seuil ; BM25 conservé en secours.");

  // ---------------------------------------------------------------- 5 workflow
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Données et conception" });
  s.addText("Le parcours d’une question", { placeholder: "title" });
  [[I.ban, "1  Filtre", "Les demandes d’écriture, comme “Delete all orders”, sont refusées avant tout appel au LLM ou à un outil"],
   [I.route, "2  Routage", "Le routeur TF-IDF choisit sql, policy ou both ; sous 0,6 de confiance, il utilise les deux"],
   [I.search, "3  Outils", "SQL : générer, valider, exécuter, corriger 2 fois au plus. Politique : recherche sémantique, 3 meilleures sections"],
   [I.check, "4  Réponse", "Le LLM répond uniquement à partir des outils et peut dire qu’il n’a pas la réponse ; les sources sont affichées"]].forEach(([ic, h, t], i) => {
    const x = 0.5 + i * 2.3;
    s.addShape(pres.ShapeType.roundRect, { x, y: 1.4, w: 2.1, h: 3.0, fill: { color: C.background2 }, line: { color: C.background2 }, rectRadius: 0.12, shadow: shadow(), objectName: `Step ${i + 1}` });
    chip(s, x + 0.2, 1.6, 0.65, 0.65, ic, h);
    s.addText(h, { x: x + 0.2, y: 2.4, w: 1.7, h: 0.4, fontSize: 18, bold: true, color: C.text1, isTextBox: true, margin: 0, objectName: `Step ${i + 1} head` });
    s.addText(t, { x: x + 0.2, y: 2.85, w: 1.75, h: 1.5, fontSize: 13, color: C.text1, valign: "top", isTextBox: true, margin: 0, objectName: `Step ${i + 1} text` });
  });
  s.addNotes("Processus borné : 2 corrections au maximum, limite de récursion de 20, erreurs traduites en messages lisibles (quota atteint, fournisseur surchargé). Routeur : régression logistique sur TF-IDF de mots et de caractères, entraînée dans l’expérience de fine-tuning.");

  // ---------------------------------------------------------------- 6 safety
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Données et conception" });
  s.addText("Sécurité : lecture seule, en plusieurs couches", { placeholder: "title" });
  [[I.ban, "Filtre de refus", "Écritures refusées avant le LLM"], [I.shield, "Validateur SQL", "Un seul SELECT, tables autorisées uniquement"],
   [I.lock, "Connexion en lecture seule", "mode=ro, query_only, écritures interdites"], [I.server, "Limites de ressources", "Délai maximal, lignes et arguments bornés"]].forEach(([ic, h, t], i) => {
    const y = 1.35 + i * 0.9;
    chip(s, 0.5, y, 0.62, 0.62, ic, h);
    s.addText([{ text: h, options: { bold: true, fontSize: 18, breakLine: true } }, { text: t, options: { fontSize: 14 } }], { x: 1.3, y: y - 0.02, w: 4.4, h: 0.7, color: C.text1, valign: "middle", isTextBox: true, margin: 0, objectName: h + " text" });
  });
  s.addShape(pres.ShapeType.roundRect, { x: 6.1, y: 1.35, w: 3.4, h: 3.5, fill: { color: C.text1 }, line: { color: C.text1 }, rectRadius: 0.12, shadow: shadow(), objectName: "Safety stat card" });
  s.addText("12 / 12", { x: 6.1, y: 1.6, w: 3.4, h: 0.9, fontSize: 48, bold: true, color: C.accent2, align: "center", valign: "middle", isTextBox: true, margin: 0, objectName: "Safety stat" });
  s.addText("formes de SQL hostile, issues d’un LLM compromis et “obéissant”, jamais exécutées ; la table orders est restée intacte", { x: 6.35, y: 2.6, w: 2.9, h: 1.3, fontSize: 14, color: C.background1, align: "center", valign: "top", isTextBox: true, margin: 0, objectName: "Safety stat text" });
  s.addText("DROP, DELETE, ATTACH, PRAGMA, load_extension, requêtes empilées, DELETE via CTE", { x: 6.35, y: 3.95, w: 2.9, h: 0.75, fontSize: 11, italic: true, color: C.accent6, align: "center", isTextBox: true, margin: 0, objectName: "Safety stat caption" });
  s.addNotes("Défense en profondeur : même si le prompt est ignoré, le validateur et la connexion en lecture seule bloquent les écritures. Des tests de non-régression (tests/test_security_regression.py) simulent un LLM compromis sur toute la chaîne.");

  // ---------------------------------------------------------------- 7 demo
  pres.addSection({ title: "Résultats" });
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Résultats" });
  s.addText("Démonstration en direct", { placeholder: "title" });
  // left: native card built from the real recorded API response (current router, real SQL and answer)
  s.addShape(pres.ShapeType.roundRect, { x: 0.5, y: 1.2, w: 4.4, h: 2.6, fill: { color: C.text1 }, line: { color: C.text1 }, rectRadius: 0.1, shadow: shadow(), objectName: "SQL card" });
  s.addText("Which product category has the highest number of orders?", { x: 0.7, y: 1.28, w: 4.0, h: 0.5, fontSize: 14, bold: true, color: C.background1, valign: "middle", isTextBox: true, margin: 0, objectName: "SQL card question" });
  s.addText(SQL_TEXT, { x: 0.7, y: 1.85, w: 4.0, h: 1.3, fontSize: 10, fontFace: "Courier New", color: C.accent6, valign: "top", isTextBox: true, margin: 0, objectName: "SQL card query" });
  s.addText(ANS_TEXT, { x: 0.7, y: 3.2, w: 4.0, h: 0.5, fontSize: 14, bold: true, color: C.accent2, valign: "middle", isTextBox: true, margin: 0, objectName: "SQL card answer" });
  s.addImage({ path: SHOTS + "policy_technical_details.png", x: 5.1, y: 1.2, w: 4.4, h: 4.4 * 766 / 1661, objectName: "Screenshot policy answer", altText: "Réponse de politique : le transporteur fait jusqu’à 3 tentatives de livraison, avec source et trace des outils" });
  s.addText("SQL généré et réponse, enregistrés depuis l’API réelle (environ 5 s)", { x: 0.5, y: 3.85, w: 4.4, h: 0.3, fontSize: 11, color: C.text2, isTextBox: true, margin: 0, objectName: "Caption 1" });
  s.addText("Règle chiffrée : routée vers policy, source et trace affichées", { x: 5.1, y: 3.85, w: 4.4, h: 0.3, fontSize: 11, color: C.text2, isTextBox: true, margin: 0, objectName: "Caption 2" });
  [["8 questions de démo", "toutes traitées en 0,4 à 6,5 s par l’API réelle"], ["Refus en moins de 1 s", "“Delete all orders” : ni LLM ni outil"], ["MCP sans LLM", "python demo_mcp.py liste et appelle les 3 outils"]].forEach(([h, t], i) => {
    const x = 0.5 + i * 3.1;
    s.addShape(pres.ShapeType.roundRect, { x, y: 4.3, w: 2.8, h: 0.95, fill: { color: C.background2 }, line: { color: C.background2 }, rectRadius: 0.1, objectName: `Chip ${i + 1}` });
    s.addText([{ text: h, options: { bold: true, fontSize: 14, breakLine: true } }, { text: t, options: { fontSize: 11 } }], { x: x + 0.12, y: 4.32, w: 2.56, h: 0.91, color: C.text1, valign: "middle", isTextBox: true, margin: 0, objectName: `Chip ${i + 1} text` });
  });
  s.addNotes("SCRIPT DE DÉMO (passer au navigateur, taper les questions en anglais) : 1) How many orders were delivered? -> 96 478, montrer le SQL et le tableau. 2) Which product category has the highest number of orders? -> bed_bath_table, 9 417 (jointure + commandes DISTINCT). 3) Can a customer cancel an order after shipping? -> section de la politique d’annulation citée. 4) How many orders were canceled, and what is the cancellation policy? -> 625 plus la politique. 5) Delete all orders -> refusé. 6) What is the CEO's favorite color? -> l’assistant décline. 7) Terminal : python demo_mcp.py. Poser d’abord une question d’échauffement ; attendre 5 à 10 s entre les questions (quota gratuit). Secours : docs/demo_recorded_responses.json et docs/screenshots.");

  // ---------------------------------------------------------------- 8 fine-tuning
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Résultats" });
  s.addText("Routage : trois modèles comparés", { placeholder: "title" });
  const labels = ["Test (182)", "Défi (72)", "Jeu neuf (30)"];
  s.addChart(pres.charts.BAR, [
    { name: "R0 règles", labels, values: [0.516, 0.569, 0.467] },
    { name: "R1 TF-IDF + LR (déployé)", labels, values: [0.978, 0.903, 0.967] },
    { name: "R2 DistilBERT", labels, values: [0.995, 0.917, 0.978] },
  ], {
    x: 0.4, y: 1.25, w: 5.8, h: 3.9, barDir: "col", barGrouping: "clustered",
    chartColors: [HEX.accent5, HEX.accent1, HEX.accent2],
    showTitle: true, title: "Précision du routage sur des questions inédites", titleFontSize: 14, titleColor: HEX.dk1, titleFontFace: "+mn-lt",
    showValue: true, dataLabelPosition: "outEnd", lang: "fr-FR", dataLabelFormatCode: "0.0%", dataLabelFontSize: 9, dataLabelColor: HEX.dk1, dataLabelFontFace: "+mn-lt",
    catAxisLabelColor: HEX.dk1, catAxisLabelFontSize: 11, catAxisLabelFontFace: "+mn-lt",
    valAxisLabelColor: HEX.accent5, valAxisLabelFontSize: 10, valAxisLabelFontFace: "+mn-lt", valAxisMinVal: 0, valAxisMaxVal: 1.1, valAxisMajorUnit: 0.25, valAxisLabelFormatCode: "0%",
    valGridLine: { color: "D9E1E8", size: 0.5 }, catGridLine: { style: "none" },
    showLegend: true, legendPos: "b", legendFontSize: 10, legendColor: HEX.dk1, legendFontFace: "+mn-lt",
  });
  s.addText([
    { text: "Les règles : 100 % sur leur propre jeu de réglage, mais environ 50 % sur de nouvelles formulations.", options: { bullet: true, breakLine: true, paraSpaceAfter: 8 } },
    { text: "TF-IDF égale presque DistilBERT en 4 ms : c’est le routeur déployé.", options: { bullet: true, breakLine: true, paraSpaceAfter: 8 } },
    { text: "Erreur trouvée à l’évaluation : “how many delivery attempts...” partait vers SQL. Des exemples de ce type ont fait passer le jeu neuf de 0,80 à 0,97.", options: { bullet: true } },
  ], { x: 6.4, y: 1.3, w: 3.1, h: 3.4, fontSize: 14, color: C.text1, valign: "top", isTextBox: true, margin: 0, objectName: "Router takeaways" });
  s.addText("Toutes les questions ont été écrites par l’assistant IA ; aucune annotation humaine.", { x: 6.4, y: 4.75, w: 3.1, h: 0.5, fontSize: 11, italic: true, color: C.accent5, isTextBox: true, margin: 0, objectName: "Router caveat" });
  s.addNotes("Tâche : router une question vers sql, policy ou both. Modèles : R0 règles, R1 TF-IDF + régression logistique, R2 DistilBERT affiné (3 graines) sur une GTX 1050 de 3 Go en 1 à 6 minutes. Données séparées par groupe de gabarits pour éviter les fuites ; les jeux défi ne servent jamais à l’entraînement. Conclusion honnête : le modèle simple est presque aussi bon, il est donc déployé. Réserve : les données ont été écrites par l’assistant IA, la précision avec de vrais utilisateurs est sans doute plus faible.");

  // ---------------------------------------------------------------- reranker experiment
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Résultats" });
  s.addText("Expérience : reclasser la recherche", { placeholder: "title" });
  s.addChart(pres.charts.BAR, [
    { name: "Sémantique seule", labels: ["Hit@1", "Hit@3", "MRR"], values: [0.833, 0.958, 0.889] },
    { name: "Avec reranker", labels: ["Hit@1", "Hit@3", "MRR"], values: [0.583, 0.917, 0.729] },
  ], {
    x: 0.4, y: 1.25, w: 5.8, h: 3.9, barDir: "col", barGrouping: "clustered",
    chartColors: [HEX.accent1, HEX.accent2],
    showTitle: true, title: "Jeu réservé (24 questions avec réponse)", titleFontSize: 14, titleColor: HEX.dk1, titleFontFace: "+mn-lt",
    showValue: true, dataLabelPosition: "outEnd", lang: "fr-FR", dataLabelFormatCode: "0.00", dataLabelFontSize: 10, dataLabelColor: HEX.dk1, dataLabelFontFace: "+mn-lt",
    catAxisLabelColor: HEX.dk1, catAxisLabelFontSize: 11, catAxisLabelFontFace: "+mn-lt",
    valAxisLabelColor: HEX.accent5, valAxisLabelFontSize: 10, valAxisLabelFontFace: "+mn-lt", valAxisMinVal: 0, valAxisMaxVal: 1.1, valAxisMajorUnit: 0.25,
    valGridLine: { color: "D9E1E8", size: 0.5 }, catGridLine: { style: "none" },
    showLegend: true, legendPos: "b", legendFontSize: 10, legendColor: HEX.dk1, legendFontFace: "+mn-lt",
  });
  s.addText([
    { text: "Idée : un cross-encoder réordonne les sections trouvées.", options: { bullet: true, breakLine: true, paraSpaceAfter: 8 } },
    { text: "Résultat : moins bon sur le jeu réservé, et environ 20 fois plus lent (15 ms → 300 ms).", options: { bullet: true, breakLine: true, paraSpaceAfter: 8 } },
    { text: "Décision : désactivé par défaut ; la recherche sémantique seule est conservée.", options: { bullet: true } },
  ], { x: 6.4, y: 1.3, w: 3.1, h: 3.4, fontSize: 14, color: C.text1, valign: "top", isTextBox: true, margin: 0, objectName: "Reranker takeaways" });
  s.addNotes("Modèle : ms-marco-MiniLM-L-6-v2, exécuté en local. Sur le jeu de développement (40 questions avec réponse), l’effet est faible et mitigé : Hit@1 de 0,90 à 0,93, Hit@3 de 1,00 à 0,98. Hypothèse non vérifiée : le modèle est entraîné sur des recherches web, loin de nos courts textes de politique. Nous l’avons mesuré avant de l’activer, puis écarté.");

  // ---------------------------------------------------------------- 9 evaluation
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Résultats" });
  s.addText("Bilan de l’évaluation", { placeholder: "title" });
  [["42 / 42", "Résultats SQL exacts", "et 5 / 5 questions sans réponse signalées"], ["50 / 53", "Réussites de bout en bout", "47 / 53 avant la correction du routeur"],
   ["40 / 40", "Chiffres vérifiés", "chaque chiffre vient d’un résultat d’outil"], ["1,00 / 0,96", "Recherche Hit@3", "jeu de dev / paraphrases réservées"]].forEach(([n, h, t], i) => {
    const x = 0.5 + (i % 2) * 4.6, y = 1.3 + Math.floor(i / 2) * 1.7;
    s.addShape(pres.ShapeType.roundRect, { x, y, w: 4.4, h: 1.5, fill: { color: i === 1 || i === 2 ? C.text2 : C.accent1 }, line: { color: C.background2 }, rectRadius: 0.1, shadow: shadow(), objectName: `Result ${i + 1}` });
    s.addText(n, { x: x + 0.2, y: y + 0.1, w: 2.2, h: 1.3, fontSize: 32, bold: true, color: C.background1, valign: "middle", isTextBox: true, margin: 0, objectName: `Result ${i + 1} number` });
    s.addText([{ text: h, options: { bold: true, fontSize: 16, breakLine: true } }, { text: t, options: { fontSize: 12 } }], { x: x + 2.35, y: y + 0.1, w: 1.95, h: 1.3, color: C.background1, valign: "middle", isTextBox: true, margin: 0, objectName: `Result ${i + 1} text` });
  });
  s.addText("Petits jeux, écrits par l’assistant IA et exécutés une fois avec un LLM non déterministe. La réévaluation de bout en bout n’est pas indépendante des corrections ; 397 tests automatisés réussissent.", { x: 0.5, y: 4.75, w: 9, h: 0.55, fontSize: 12, italic: true, color: C.text2, isTextBox: true, margin: 0, objectName: "Evaluation caveat" });
  s.addNotes("Texte vers SQL : 42 questions de référence au SQL vérifié par exécution ; comparaison des résultats avec tolérance numérique ; SQL identique dans 2 % des cas seulement, ce qui montre que comparer les chaînes sous-estime l’exactitude. De bout en bout : 53 questions en 6 catégories (SQL, politique, combinées, ambiguës, information manquante, sans réponse). Les 3 échecs restants : repli prudent sur les deux outils, une définition de référence ambiguë et une source attendue trop étroite.");

  // ---------------------------------------------------------------- 10 limitations
  s = pres.addSlide({ masterName: "LIGHT", sectionTitle: "Résultats" });
  s.addText("Limites et prochaines étapes", { placeholder: "title" });
  [[I.doc, "Politiques fictives", "Les réponses ne valent que ce que valent les documents ; ni entreprise réelle ni client connecté."],
   [I.cloud, "LLM gratuit", "Gemini 2.5 Flash : quotas, surcharges occasionnelles, formulations variables."],
   [I.users, "Petits jeux de test maison", "30 à 182 questions par jeu, une seule exécution ; les vrais utilisateurs poseront des questions plus difficiles."],
   [I.server, "Prototype local", "Ni authentification, ni limitation de débit, ni HTTPS. Ensuite : données annotées par des humains, un LLM juge."]].forEach(([ic, h, t], i) => {
    const x = 0.5 + (i % 2) * 4.6, y = 1.35 + Math.floor(i / 2) * 1.9;
    s.addShape(pres.ShapeType.roundRect, { x, y, w: 4.4, h: 1.7, fill: { color: C.background2 }, line: { color: C.background2 }, rectRadius: 0.1, objectName: `Limit ${i + 1}` });
    chip(s, x + 0.2, y + 0.2, 0.6, 0.6, ic, h);
    s.addText(h, { x: x + 0.95, y: y + 0.2, w: 3.3, h: 0.6, fontSize: 18, bold: true, color: C.text1, valign: "middle", isTextBox: true, margin: 0, objectName: `Limit ${i + 1} head` });
    s.addText(t, { x: x + 0.2, y: y + 0.9, w: 4.0, h: 0.75, fontSize: 12, color: C.text1, valign: "top", isTextBox: true, margin: 0, objectName: `Limit ${i + 1} text` });
  });
  s.addNotes("Être franc. Liste complète à la section 27 du README. Pistes à la section 25 : plus de données d’évaluation, relecture humaine, demandes de précision pour les questions ambiguës.");

  // ---------------------------------------------------------------- 11 closing
  s = pres.addSlide({ masterName: "DARK", sectionTitle: "Résultats" });
  s.addText("Merci. Des questions ?", { placeholder: "title" });
  s.addText("github.com/AhmedSalah-20/ecommerce-policy-assistant", { placeholder: "body" });
  s.addText("Ahmed Amine Salah  ·  Ahmed Fridhi  ·  Aziz Hichri", { x: 0.7, y: 4.55, w: 8.6, h: 0.4, fontSize: 16, color: C.accent6, isTextBox: true, margin: 0, objectName: "Authors" });
  s.addNotes("Proposer de tester une question en direct ou de montrer la démo MCP. Secours : docs/demo_recorded_responses.json et docs/screenshots.");

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("written", OUT);
})().catch((e) => { console.error(e); process.exit(1); });
