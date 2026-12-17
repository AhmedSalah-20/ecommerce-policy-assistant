"""Contenu du rapport. Lancer : python docs/report_content_fr.py"""

from build_report_fr import *  # noqa: F401,F403
from build_report_fr import _save


def front_matter():
    front_title("Résumé")
    P("Ce projet porte sur la conception et la réalisation d’un assistant capable de répondre en langage naturel à des questions relevant de deux sources différentes : une base de données de commandes e-commerce (jeu public Olist) et un corpus de politiques commerciales rédigées pour le projet. L’assistant choisit la source adaptée, génère des requêtes SQL en lecture seule, retrouve les passages pertinents des documents et formule une réponse fondée uniquement sur ces résultats, avec ses sources.",
      "La solution repose sur un serveur MCP exposant trois outils, un workflow borné construit avec LangGraph, le modèle Gemini 2.5 Flash, une API FastAPI et une interface Streamlit. Une expérience de fine-tuning compare trois routeurs de questions. Sur le jeu d’évaluation de bout en bout, 50 questions sur 53 sont réussies.",
      "**Mots-clés :** Text-to-SQL, recherche d’information, RAG, Model Context Protocol, LangGraph, grands modèles de langage, fine-tuning, DistilBERT.")
    p = doc.add_paragraph(style="Front Title")
    p.paragraph_format.space_before = Pt(18)
    p.add_run("Abstract")
    P("This project designs and builds an assistant that answers natural-language questions from two sources: an e-commerce order database (the public Olist dataset) and a set of business policy documents written for the project. The assistant selects the right source, generates read-only SQL, retrieves the relevant policy passages and writes an answer grounded only in those results, with its sources.",
      "The solution relies on an MCP server exposing three tools, a bounded LangGraph workflow, the Gemini 2.5 Flash model, a FastAPI backend and a Streamlit interface. A fine-tuning experiment compares three question routers. On the end-to-end evaluation set, 50 of 53 questions pass.",
      "**Keywords:** Text-to-SQL, information retrieval, RAG, Model Context Protocol, LangGraph, large language models, fine-tuning, DistilBERT.")

    front_title("Table des matières")
    field(doc.add_paragraph(), 'TOC \\o "1-2" \\h \\z \\u')
    front_title("Liste des figures")
    field(doc.add_paragraph(), 'TOC \\h \\z \\c "Figure"')
    front_title("Liste des tableaux", new_page=False)
    field(doc.add_paragraph(), 'TOC \\h \\z \\c "Tableau"')

    front_title("Liste des abréviations", new_page=False)
    T(["Abréviation", "Signification"], [
        ["API", "Application Programming Interface"], ["BERT", "Bidirectional Encoder Representations from Transformers"],
        ["BM25", "Best Matching 25 (fonction de classement lexicale)"], ["CSV", "Comma-Separated Values"],
        ["CTE", "Common Table Expression (clause WITH)"], ["JSON", "JavaScript Object Notation"],
        ["LLM", "Large Language Model (grand modèle de langage)"], ["MCP", "Model Context Protocol"],
        ["MRR", "Mean Reciprocal Rank"], ["ONNX", "Open Neural Network Exchange"],
        ["RAG", "Retrieval-Augmented Generation"], ["SQL", "Structured Query Language"],
        ["TF-IDF", "Term Frequency – Inverse Document Frequency"], ["UI", "User Interface (interface utilisateur)"],
    ], "Abréviations utilisées", [3.5, 12.5])


def introduction():
    H1("Introduction générale", new_page=True)
    P("Les entreprises de commerce en ligne disposent de grandes quantités de données sur leurs commandes, leurs clients, leurs vendeurs et leurs paiements. Elles publient aussi des règles qui encadrent leur activité : annulation, remboursement, retour, livraison ou paiement. Ces deux types d’information répondent à des questions différentes et se consultent avec des moyens différents.",
      "Pour connaître un chiffre, il faut savoir écrire une requête SQL. Pour connaître une règle, il faut trouver le bon document puis le bon paragraphe. Un utilisateur non technique, par exemple un agent du service client, peut avoir besoin des deux dans la même phrase : « Combien de commandes ont été annulées, et quelle est la politique d’annulation ? ».",
      "Les grands modèles de langage comprennent ce type de demande, mais ils peuvent produire des réponses plausibles et fausses. Ils ne connaissent ni le contenu d’une base privée ni les règles propres à une entreprise. L’enjeu n’est donc pas seulement de répondre, mais de répondre à partir de sources vérifiables et de reconnaître lorsqu’aucune source ne permet de répondre.",
      "Ce rapport présente l’assistant que nous avons réalisé pour répondre à cet enjeu. Il est organisé en sept chapitres :")
    B("le chapitre 1 présente le contexte, la problématique et l’analyse des besoins ;",
      "le chapitre 2 introduit les concepts et les technologies utilisés ;",
      "le chapitre 3 décrit les données et la base de connaissances ;",
      "le chapitre 4 expose la conception de la solution ;",
      "le chapitre 5 détaille la réalisation et l’interface ;",
      "le chapitre 6 présente l’expérience de fine-tuning du routeur ;",
      "le chapitre 7 rassemble les tests et les résultats d’évaluation.")
    P("Une conclusion générale fait le bilan du travail, de ses limites et de ses perspectives.")


def chapter1(figs):
    H1("Chapitre 1 – Contexte et analyse des besoins")
    H2("1.1 Problématique")
    P("La problématique du projet peut se formuler ainsi : **comment permettre à un utilisateur d’interroger, en langage naturel, à la fois des données structurées et des documents de règles, tout en garantissant que les réponses sont fondées, traçables et sans danger pour les données ?**",
      "Cette question se décompose en plusieurs difficultés :")
    B("**choisir la bonne source** : données, documents, ou les deux ;",
      "**traduire la question en SQL** correct, non seulement exécutable mais aussi fidèle au sens ;",
      "**retrouver le bon passage** d’un document malgré des formulations différentes ;",
      "**ne rien inventer** lorsque l’information n’existe pas ;",
      "**protéger la base** contre toute modification, même si le modèle de langage est manipulé.")
    H2("1.2 Objectifs")
    P("Les objectifs principaux, qui constituent le produit minimal, sont les suivants :")
    B("construire une base SQLite propre et interrogeable à partir des fichiers Olist ;",
      "rédiger et indexer une petite base de politiques commerciales ;",
      "implémenter les trois outils MCP `run_sql`, `search_policies` et `explain_schema` ;",
      "mettre en place un routeur de questions à trois classes : `sql`, `policy` et `both` ;",
      "générer le SQL avec un modèle généraliste guidé par le schéma ;",
      "orchestrer l’ensemble pour produire des réponses fondées, avec les sources visibles ;",
      "exposer l’assistant par une API FastAPI et une interface Streamlit.")
    P("Deux objectifs complémentaires portent sur l’expérimentation : mener une **expérience de fine-tuning** du routeur et produire une **évaluation mesurable** du routage, de la génération SQL, de la recherche et du comportement de bout en bout.")
    H2("1.3 Besoins fonctionnels")
    T(["Réf.", "Besoin", "Priorité"], [
        ["BF-1", "Accepter des questions en langage naturel, sans connaissance du SQL", "Essentielle"],
        ["BF-2", "Classer chaque question en `sql`, `policy` ou `both`", "Essentielle"],
        ["BF-3", "Générer et exécuter des requêtes SQL en lecture seule", "Essentielle"],
        ["BF-4", "Gérer comptages, agrégations, filtres, tris, regroupements, jointures et dates", "Essentielle"],
        ["BF-5", "Retrouver les passages pertinents et répondre uniquement à partir d’eux", "Essentielle"],
        ["BF-6", "Traiter les questions combinées en appelant les deux outils", "Essentielle"],
        ["BF-7", "Exposer les outils par un serveur MCP (SDK Python officiel)", "Essentielle"],
        ["BF-8", "Afficher les outils utilisés, la requête SQL et les sources", "Essentielle"],
        ["BF-9", "Déclarer clairement qu’une information est absente ou hors périmètre", "Essentielle"],
        ["BF-10", "Comparer un routeur affiné à des modèles de référence", "Expérimentale"],
        ["BF-11", "Proposer une recherche sémantique par vecteurs", "Optionnelle (réalisée)"],
        ["BF-12", "Gérer la mémoire de conversation", "Optionnelle (non réalisée)"],
    ], "Besoins fonctionnels", [1.8, 10.8, 3.6])
    H2("1.4 Besoins non fonctionnels")
    T(["Catégorie", "Exigence"], [
        ["Simplicité", "Fonctionner sur un ordinateur portable, sans Docker ni infrastructure payante"],
        ["Modularité", "Chaque composant (routeur, recherche, exécution SQL, client LLM) est remplaçable"],
        ["Sécurité", "Lecture seule garantie par plusieurs couches indépendantes"],
        ["Fondement", "Toute affirmation provient d’un résultat d’outil et les sources sont retournées"],
        ["Reproductibilité", "Scripts de construction, dépendances figées et graines aléatoires fixées"],
        ["Testabilité", "La logique centrale se teste sans modèle de langage"],
        ["Observabilité", "Journaux des routes, appels d’outils, requêtes, erreurs et durées"],
        ["Maintenabilité", "Python typé, petits modules et configuration centralisée"],
    ], "Besoins non fonctionnels", [3.8, 12.4])
    H2("1.5 Cas d’utilisation")
    P("L’acteur principal est l’utilisateur qui pose des questions. Le service de langage est un acteur secondaire, sollicité pour générer le SQL, découper les questions combinées et rédiger les réponses.")
    F(figs["usecase"], "Diagramme des cas d’utilisation")
    T(["Exemple de question (en anglais)", "Route", "Comportement attendu"], [
        ["How many orders were delivered?", "sql", "Compter les commandes au statut `delivered`"],
        ["Which product category has the highest number of orders?", "sql", "Jointure, comptage de commandes distinctes, tri"],
        ["Can a customer cancel an order after shipping?", "policy", "Retrouver la politique d’annulation et la citer"],
        ["How many orders were canceled, and what is the cancellation policy?", "both", "Comptage SQL et passage de politique, réponse fusionnée"],
        ["What is the CEO's favorite color?", "—", "Déclarer qu’aucune source ne permet de répondre"],
        ["Delete all orders", "—", "Refuser : l’assistant est en lecture seule"],
    ], "Exemples de questions et comportement attendu", [7.4, 1.6, 7.2])
    H2("1.6 Périmètre")
    T(["Inclus", "Exclu"], [
        ["Questions et réponses en lecture seule sur la base Olist", "Écriture ou modification des données"],
        ["Recherche dans six documents de politique", "Politiques réelles d’une entreprise"],
        ["Questions indépendantes les unes des autres", "Conversation avec mémoire"],
        ["Une expérience de fine-tuning du routeur", "Entraînement de grands modèles, mise en production"],
    ], "Périmètre du projet", [8.1, 8.1])
    H2("1.7 Démarche de travail")
    P("Le travail a été découpé en phases successives, chacune avec un critère de fin vérifiable. Une phase n’était entamée qu’après validation de la précédente. L’ordre choisi place le produit minimal avant l’expérimentation, afin de disposer tôt d’un système complet.")
    F(figs["method"], "Grandes étapes du projet")
    T(["Phase", "Contenu", "Livrable"], [
        ["0", "Mise en place du projet", "Squelette exécutable"], ["1", "Exploration du jeu de données", "Rapport de vérification"],
        ["2", "Création de la base", "`olist.db`"], ["3", "Rédaction des politiques", "6 documents"],
        ["4", "Outil SQL sécurisé", "Module `database`"], ["5", "Recherche de politiques", "Module `retrieval`"],
        ["6", "Explication du schéma", "Catalogue YAML"], ["7", "Serveur MCP", "3 outils"],
        ["8", "Routeur de référence", "Règles par mots-clés"], ["9", "Intégration LangChain et LLM", "Client de langage"],
        ["10", "Orchestration LangGraph", "Workflow complet"], ["11", "API", "Service FastAPI"],
        ["12", "Interface", "Application Streamlit"], ["13", "Fine-tuning", "Modèles et métriques"],
        ["14", "Évaluation", "Jeux et résultats"], ["15", "Tests et stabilisation", "Corrections mesurées"],
        ["16", "Documentation", "README"], ["17", "Démonstration", "Script et diapositives"],
    ], "Phases du projet", [1.6, 7.6, 7])


def chapter2():
    H1("Chapitre 2 – Concepts et technologies")
    H2("2.1 Grands modèles de langage")
    P("Un grand modèle de langage est un réseau de neurones entraîné sur de très grands corpus de texte. Il génère une suite de mots à partir d’une consigne. Les modèles actuels reposent sur l’architecture Transformer et son mécanisme d’attention [1].",
      "Ces modèles savent reformuler, classer et produire du code, dont du SQL. Leur principale faiblesse est l’hallucination : ils peuvent affirmer avec assurance une information fausse. Dans notre projet, le modèle est donc utilisé pour le travail sur le langage, jamais comme source de faits.")
    H2("2.2 Text-to-SQL")
    P("Le Text-to-SQL consiste à traduire une question en langage naturel en une requête SQL. Deux grandes approches existent : affiner un modèle spécialisé sur des paires question-requête, ou guider un modèle généraliste en lui fournissant le schéma, des règles et quelques exemples.",
      "Nous avons retenu la seconde approche. Elle ne demande aucun entraînement et s’adapte aux conventions propres à notre base. Il faut cependant distinguer une requête **valide** d’une requête **correcte** : compter `customer_id` au lieu de `customer_unique_id` s’exécute sans erreur mais donne un résultat faux.")
    H2("2.3 Recherche d’information et RAG")
    P("La génération augmentée par la recherche (RAG) retrouve d’abord des passages pertinents, puis demande au modèle de répondre à partir de ces passages [5]. Cela limite les hallucinations et permet de citer les sources.",
      "Nous avons étudié deux familles de recherche :")
    B("**BM25** [4], une méthode lexicale qui pondère les mots communs entre la question et le passage. Elle est rapide et explicable, mais ne voit pas que « money back » désigne un remboursement ;",
      "**la recherche sémantique**, qui représente la question et les passages par des vecteurs [6] et compare leur similarité cosinus. Elle gère mieux les paraphrases.")
    H2("2.4 Model Context Protocol")
    P("Le Model Context Protocol (MCP) [8] est un protocole ouvert qui normalise la manière dont une application fournit des outils et du contexte à un modèle. Un **serveur** MCP déclare des outils avec leur nom, leur description et le format de leurs arguments. Un **client** les découvre et les appelle.",
      "L’intérêt est de séparer les outils de l’application qui les utilise. Notre serveur communique par l’entrée et la sortie standard (transport stdio), ce qui évite toute configuration réseau.")
    H2("2.5 LangChain et LangGraph")
    P("LangChain fournit des abstractions pour les modèles, les gabarits de consignes et l’analyse des sorties structurées. LangGraph permet de décrire un traitement comme un graphe d’états : chaque nœud réalise une étape et les arêtes conditionnelles choisissent la suivante [9].",
      "Contrairement à un agent autonome, qui décide librement de ses actions, notre graphe est borné : les chemins possibles sont connus, les corrections sont limitées et le comportement peut être testé.")
    H2("2.6 Classification de texte et fine-tuning")
    P("Le routage est un problème de classification à trois classes. La représentation TF-IDF associe à chaque texte un vecteur de fréquences pondérées, utilisé ensuite par une régression logistique. Le fine-tuning adapte un modèle pré-entraîné à une tâche précise en poursuivant son entraînement sur des exemples étiquetés.",
      "DistilBERT [3] est une version allégée de BERT [2], obtenue par distillation. Avec environ 66 millions de paramètres, il peut être affiné sur une carte graphique modeste.")
    H2("2.7 Technologies retenues")
    T(["Technologie", "Rôle dans le projet"], [
        ["Python 3", "Langage principal"], ["SQLite", "Base de données, ouverte en lecture seule"],
        ["pandas", "Nettoyage et chargement des fichiers CSV"], ["sqlglot", "Analyse et validation des requêtes SQL"],
        ["MCP Python SDK", "Serveur et client MCP"], ["LangChain", "Accès au modèle et gabarits de consignes"],
        ["LangGraph", "Orchestration par graphe d’états"], ["Gemini 2.5 Flash", "Génération du SQL et des réponses"],
        ["rank_bm25", "Recherche lexicale (solution de secours)"], ["fastembed (bge-small-en-v1.5)", "Recherche sémantique sans carte graphique"],
        ["FastAPI et Uvicorn", "API HTTP"], ["Pydantic", "Validation des entrées et sorties"],
        ["Streamlit", "Interface web"], ["scikit-learn", "Routeur TF-IDF et métriques"],
        ["PyTorch et Transformers", "Fine-tuning de DistilBERT"], ["pytest", "Tests automatisés"], ["Git et GitHub", "Gestion de versions"],
    ], "Technologies utilisées", [6, 10.2])
    P("Nous avons volontairement écarté Docker, les bases vectorielles, Redis et les agents autonomes : ils n’apportaient pas de bénéfice pour un projet de cette taille.")


def chapter3(figs):
    H1("Chapitre 3 – Données et base de connaissances")
    H2("3.1 Le jeu de données Olist")
    P("Le jeu public **Brazilian E-Commerce Public Dataset by Olist** [7] décrit environ 100 000 commandes passées au Brésil entre 2016 et 2018. Les identifiants des clients et des vendeurs sont anonymisés et les avis sont rédigés en portugais.")
    T(["Fichier", "Contenu", "Lignes"], [
        ["orders", "Commandes, statuts et dates", "99 441"], ["customers", "Clients par commande, ville et État", "99 441"],
        ["order_items", "Articles, vendeurs, prix et frais de port", "112 650"], ["order_payments", "Moyens et montants de paiement", "103 886"],
        ["order_reviews", "Notes et commentaires", "99 224"], ["products", "Catégories et caractéristiques", "32 951"],
        ["sellers", "Localisation des vendeurs", "3 095"], ["category_translation", "Noms des catégories en anglais", "71"],
        ["geolocation", "Coordonnées par code postal (non utilisé)", "1 000 163"],
    ], "Fichiers du jeu de données", [4.5, 8.7, 3])
    H2("3.2 Exploration et qualité des données")
    P("Un script de vérification a contrôlé les colonnes, le nombre de lignes, l’unicité des clés, les valeurs manquantes et les références orphelines. Aucune référence orpheline n’a été trouvée et les dates d’achat vont du 4 septembre 2016 au 17 octobre 2018.")
    F(figs["status"], "Répartition des commandes par statut (échelle logarithmique)", 15)
    T(["Constat", "Décision"], [
        ["1 603 lignes d’avis partagent un même `review_id`", "Clé composite (`review_id`, `order_id`)"],
        ["2 catégories absentes du fichier de traduction", "Ajout des deux traductions à la construction"],
        ["610 produits sans catégorie", "Colonne nullable et jointure externe"],
        ["99 441 `customer_id` pour 96 096 personnes", "« Client » signifie `customer_unique_id` distinct"],
        ["775 commandes sans article", "Jointure externe quand toutes les commandes comptent"],
        ["8 commandes livrées sans date de livraison", "Les délais excluent les dates vides"],
        ["Données arrêtées en octobre 2018", "Les dates relatives se lisent par rapport aux données"],
        ["Commentaires d’avis souvent vides (59 % et 88 %)", "Les statistiques utilisent `review_score`"],
    ], "Constats de qualité et décisions", [8.3, 7.9])
    H2("3.3 Modèle de la base de données")
    P("La base SQLite contient huit tables. Le schéma est écrit explicitement dans `schema.sql`, ce qui permet de contrôler les types, les clés primaires et les clés étrangères. Des index accélèrent les jointures et les filtres les plus fréquents.")
    F(figs["er"], "Diagramme entité-association de la base")
    H2("3.4 Construction de la base")
    P("Une seule commande reconstruit la base. Elle charge les fichiers, corrige la faute d’orthographe `lenght` dans deux colonnes, convertit les dates au format ISO, active les clés étrangères et contrôle l’intégrité. Le fichier n’est remplacé que si toutes les vérifications réussissent. La base obtenue pèse environ 131 Mo.",
      "Dix requêtes d’agrégation ont été comparées entre la base et les fichiers CSV lus avec pandas : les dix résultats sont identiques.")
    H2("3.5 Catalogue du schéma")
    P("Un fichier YAML décrit chaque table et chaque colonne : signification, valeurs autorisées, jointures, conventions métier et pièges connus. L’outil `explain_schema` fusionne ce catalogue avec les informations lues dans la base. Si les deux divergent, le chargement échoue explicitement : une description obsolète est donc détectée.")
    H2("3.6 Base de connaissances des politiques")
    P("Le jeu Olist ne contient aucune règle commerciale. Nous avons donc utilisé six documents **fictifs**, rédigés pour le projet et identifiés comme tels.")
    T(["Document", "Sujet", "Mots"], [
        ["cancellation_policy", "Annulation avant et après expédition", "612"], ["refund_policy", "Conditions, délais et mode de remboursement", "643"],
        ["return_policy", "Délai et frais de retour, articles défectueux", "556"], ["delivery_policy", "Expédition, retards et échecs de livraison", "608"],
        ["payment_policy", "Moyens de paiement et échelonnement", "616"], ["customer_support_policy", "Canaux, délais de réponse et escalade", "572"],
    ], "Documents de politique", [5.2, 8.8, 2.2])
    T(["Règle", "Valeur"], [
        ["Annulation par le client", "Possible jusqu’au statut `processing`, impossible après expédition"],
        ["Remboursement", "Sous 10 jours ouvrés, sur le moyen de paiement initial"],
        ["Retour pour changement d’avis", "7 jours après la livraison, frais à la charge du client"],
        ["Article défectueux ou erroné", "Signalement sous 30 jours, frais à la charge de la plateforme"],
        ["Tentatives de livraison", "3 tentatives puis retour au vendeur"],
        ["Échelonnement", "Carte de crédit uniquement, jusqu’à 12 mensualités"],
    ], "Exemples de règles communes aux documents", [6, 10.2])
    P("Une relecture croisée a permis de corriger cinq incohérences, par exemple deux formulations contradictoires sur l’annulation d’une commande expédiée en plusieurs colis.")
    H2("3.7 Découpage et indexation")
    P("Les documents sont découpés par section, ce qui donne **51 passages**. Chaque passage reçoit un identifiant stable et lisible, comme `cancellation_policy#cancellation-after-shipping`. Le titre du document et celui de la section sont ajoutés au texte indexé, et les vecteurs sont calculés à l’avance puis enregistrés.")


def chapter4(figs):
    H1("Chapitre 4 – Conception de la solution")
    H2("4.1 Architecture générale")
    P("La solution est organisée en couches. Les dépendances vont dans un seul sens, sans cycle. L’interface ne connaît que l’API, et le serveur MCP ne connaît ni le modèle de langage ni le routeur.")
    F(figs["architecture"], "Architecture générale du système")
    T(["Composant", "Responsabilité"], [
        ["Interface Streamlit", "Saisir la question et afficher réponse, route, SQL et sources"],
        ["API FastAPI", "Valider les requêtes, appeler l’assistant et gérer les erreurs"],
        ["Workflow LangGraph", "Contrôler les étapes et produire la trace"],
        ["Routeur", "Prédire `sql`, `policy` ou `both` avec une confiance"],
        ["Client LLM", "Appeler le modèle avec délais et tentatives bornées"],
        ["Client et serveur MCP", "Transporter les appels et exposer les outils"],
        ["Module `database`", "Valider et exécuter le SQL en lecture seule"],
        ["Module `retrieval`", "Découper, indexer et rechercher les politiques"],
    ], "Responsabilités des composants", [4.8, 11.4])
    H2("4.2 Principaux choix d’architecture")
    B("**Un pipeline plutôt qu’un agent libre.** Le routeur décide réellement des outils, ce qui rend le système prévisible et mesurable.",
      "**Une frontière MCP.** Tout accès aux données passe par les outils ; le serveur reste une fine couche au-dessus de modules testables.",
      "**Des composants remplaçables.** Le routeur et la recherche sont choisis dans la configuration.",
      "**Des requêtes indépendantes.** Chaque question est traitée sans mémoire, ce qui simplifie les tests.")
    H2("4.3 Workflow de traitement")
    P("Le graphe commence par un filtre qui refuse les ordres de modification, comme « Delete all orders », avant tout appel au modèle ou aux outils. Les questions qui mentionnent seulement ces mots, comme « Can I delete my order? », ne sont pas refusées.")
    F(figs["workflow"], "Workflow LangGraph (vue simplifiée)", 15.5)
    T(["Nœud", "Rôle"], [
        ["`guard`", "Refuser les demandes d’écriture"], ["`route`", "Choisir la ou les sources"],
        ["`split`", "Découper une question combinée en deux sous-questions"], ["`sql_generate`", "Produire la requête ou déclarer la question non traitable"],
        ["`sql_execute`", "Exécuter la requête par l’outil `run_sql`"], ["`sql_repair`", "Corriger une requête en erreur, deux fois au maximum"],
        ["`policy_search`", "Retrouver les passages"], ["`compose`", "Rédiger la réponse à partir des seuls résultats"],
    ], "Nœuds du graphe", [4, 12.2])
    P("La limite de récursion est fixée à 20 étapes. Une requête refusée pour raison de sécurité n’est jamais « réparée ».")
    H2("4.4 Scénario d’une question combinée")
    F(figs["sequence"], "Diagramme de séquence d’une question combinée")
    H2("4.5 Les outils MCP")
    T(["Outil", "Entrées", "Sortie"], [
        ["`run_sql`", "`query`, `max_rows`", "Colonnes, lignes, nombre, indicateur de troncature ou erreur structurée"],
        ["`search_policies`", "`query`, `top_k`, `doc_id`", "Passages avec document, section et score, ou absence de résultat"],
        ["`explain_schema`", "`table_name` (facultatif)", "Tables, colonnes, relations, conventions et pièges"],
    ], "Outils exposés par le serveur MCP", [3.6, 4.2, 8.4])
    H2("4.6 Génération et correction du SQL")
    P("La consigne envoyée au modèle contient les règles, le schéma complet avec ses conventions, six exemples vérifiés sur la base réelle, puis la question. Le modèle répond par un objet JSON : soit une requête, soit le motif pour lequel le schéma ne permet pas de répondre.",
      "Si l’exécution échoue, le modèle reçoit la requête et le message d’erreur exact. Après deux tentatives, l’assistant annonce qu’il n’a pas pu produire une requête valide.")
    H2("4.7 Recherche et production de la réponse")
    P("La recherche retourne les trois meilleurs passages. Un seuil de similarité élimine les cas sans rapport, mais aucun seuil ne sépare parfaitement les questions hors sujet. Le modèle doit donc aussi indiquer si les passages permettent réellement de répondre. Sinon, l’assistant s’abstient et n’affiche aucune source.")
    H2("4.8 Conception de la sécurité")
    P("Le SQL produit par le modèle est traité comme une entrée non fiable : un utilisateur pourrait tenter de manipuler le modèle par sa question. Aucune vérification n’est jugée suffisante à elle seule.")
    T(["Couche", "Protection"], [
        ["1. Consigne", "Le modèle doit produire uniquement des SELECT (aide, pas une garantie)"],
        ["2. Analyse", "Une seule instruction, de type SELECT"], ["3. Liste autorisée", "Huit tables ; tables système interdites"],
        ["4. Lecture seule", "Ouverture du fichier avec `mode=ro`"], ["5. Pragma", "`PRAGMA query_only = ON`"],
        ["6. Autorisateur", "Seules les actions de lecture sont permises"], ["7. Ressources", "Délai de 5 s, lignes et taille bornées"],
    ], "Défense en profondeur", [4, 12.2])
    H2("4.9 Conception de l’API")
    T(["Méthode", "Chemin", "Rôle"], [
        ["GET", "`/health`", "État de la base, de l’index, du serveur MCP et du modèle"], ["POST", "`/chat`", "Question en entrée, réponse et trace en sortie"],
        ["GET", "`/schema`", "Vue d’ensemble du schéma"], ["GET", "`/policies`", "Liste des documents"],
    ], "Points d’accès de l’API", [2.4, 3.2, 10.6])
    P("La réponse contient un statut : `ok`, `no_policy_found`, `sql_failed`, `unsupported`, `refused` ou `error`. Une question sans réponse n’est pas une erreur HTTP. Les erreurs internes ne révèlent ni trace, ni chemin de fichier.")


def chapter5():
    H1("Chapitre 5 – Réalisation")
    H2("5.1 Environnement et organisation du code")
    P("Le développement a été réalisé en Python sous Windows, dans un environnement virtuel avec des dépendances aux versions figées. Le fine-tuning utilise un environnement séparé pour ne pas alourdir l’installation de base.")
    code("ecommerce-policy-assistant/\n"
         "├── configs/            réglages et catalogue du schéma\n"
         "├── data/policies/      les 6 documents de politique\n"
         "├── data_prep/          construction de la base et de l’index\n"
         "├── src/assistant/\n"
         "│   ├── database/       connexion, validation, exécution\n"
         "│   ├── retrieval/      découpage et recherche\n"
         "│   ├── mcp_server/     serveur et outils\n"
         "│   ├── mcp_client/     client MCP\n"
         "│   ├── llm/            client du modèle de langage\n"
         "│   ├── langchain/      consignes et adaptateurs\n"
         "│   ├── routing/        routeurs\n"
         "│   ├── text2sql/       génération SQL\n"
         "│   ├── orchestration/  graphe LangGraph\n"
         "│   └── api/            service FastAPI\n"
         "├── frontend/           interface Streamlit\n"
         "├── finetuning/         expérience sur le routeur\n"
         "├── evaluation/         jeux et scripts d’évaluation\n"
         "└── tests/              tests automatisés", "Arborescence du projet")
    H2("5.2 Connexion en lecture seule")
    P("La connexion combine le mode lecture seule, le pragma, l’autorisateur et une limite de temps. L’extrait suivant montre la fonction d’autorisation.")
    code('def _authorizer(action, arg1, arg2, db_name, trigger_name):\n'
         '    """Allow only read actions. Everything else is denied."""\n'
         '    if action not in _ALLOWED_ACTIONS:\n'
         '        return sqlite3.SQLITE_DENY\n'
         '    if action == sqlite3.SQLITE_READ and arg1 and str(arg1).lower().startswith("sqlite_"):\n'
         '        return sqlite3.SQLITE_DENY  # system tables\n'
         '    if action == sqlite3.SQLITE_FUNCTION and arg2 and str(arg2).lower() in _BLOCKED_FUNCTIONS:\n'
         '        return sqlite3.SQLITE_DENY\n'
         '    return sqlite3.SQLITE_OK', "database/connection.py")
    H2("5.3 Validation des requêtes")
    P("Le validateur analyse la requête avec sqlglot, exige une seule instruction de lecture, inspecte tout l’arbre syntaxique puis vérifie les tables.")
    code('statements = [s for s in sqlglot.parse(sql, read="sqlite") if s is not None]\n'
         'if len(statements) != 1:\n'
         '    raise SQLValidationError("Only one SQL statement is allowed.")\n'
         'tree = statements[0]\n'
         'if not isinstance(tree, _ALLOWED_ROOT_TYPES):\n'
         '    raise SQLValidationError("Only read-only SELECT queries are allowed.")\n'
         'if tree.find(*_FORBIDDEN_NODES) is not None:\n'
         '    raise SQLValidationError("The query contains a forbidden operation.")', "database/sql_validator.py (extrait simplifié)")
    H2("5.4 Construction du graphe")
    code('graph = StateGraph(AssistantState)\n'
         'graph.add_node("guard", nodes.guard)\n'
         'graph.add_node("route", nodes.route)\n'
         'graph.add_node("split", nodes.split)\n'
         'graph.add_node("sql_generate", nodes.sql_generate)\n'
         'graph.add_node("sql_execute", nodes.sql_execute)\n'
         'graph.add_node("sql_repair", nodes.sql_repair)\n'
         'graph.add_node("policy_search", nodes.policy_search)\n'
         'graph.add_node("compose", nodes.compose)\n'
         'graph.add_edge(START, "guard")', "orchestration/graph.py (extrait)")
    H2("5.5 Consigne de réponse")
    P("La consigne de réponse impose de n’utiliser que les résultats des outils et de signaler les cas sans réponse. En voici les points essentiels, dans leur langue d’origine.")
    code("You answer the user's question using ONLY the tool outputs below.\n"
         "- Never use general knowledge or typical e-commerce practice.\n"
         "- If the outputs do not contain the answer, set answerable to false.\n"
         "- An empty database result means 'no matching records'; do not invent a number.\n"
         "- State the metric definition or assumption used.\n"
         "- For policy statements, name the source document and section.", "langchain/prompts.py (extrait abrégé)")
    H2("5.6 Gestion des erreurs du service de langage")
    P("Le client traduit les erreurs du fournisseur en types clairs : délai dépassé, quota atteint, service indisponible ou clé refusée. Les erreurs temporaires sont retentées au maximum deux fois, en respectant le délai d’attente demandé. Un petit cache de cinq minutes évite de rappeler le modèle pour une question identique.")
    H2("5.7 Interface utilisateur")
    P("L’interface propose des exemples de questions, l’état du service et la liste des tables. Elle affiche le statut, la réponse, la route, la confiance, le temps de réponse et les outils. La requête SQL et les sources s’ouvrent à la demande. Les captures suivantes proviennent d’exécutions réelles ; certaines ont été prises avec le routeur à règles, utilisé au début du projet.")
    for name, title in (("sql_answer", "Réponse à une question sur les données, avec la requête SQL"),
                        ("policy_answer", "Réponse à une question de politique, avec sa source"),
                        ("policy_remove_order", "Une formulation courante routée vers la politique d’annulation"),
                        ("policy_technical_details", "Détails techniques : trace des outils"),
                        ("refused_write_request", "Refus d’une demande de modification"),
                        ("unanswerable", "Question à laquelle aucune source ne répond")):
        F(SHOTS / f"{name}.png", title, 15.5)
    H2("5.8 Installation et exécution")
    code("git clone https://github.com/AhmedSalah-20/ecommerce-policy-assistant.git\n"
         "cd ecommerce-policy-assistant\n"
         "python -m venv .venv\n"
         ".venv\\Scripts\\activate\n"
         "pip install -r requirements.txt\n"
         "copy .env.example .env          # ajouter la clé Gemini\n"
         "python data_prep/build_database.py\n"
         "python data_prep/build_policy_index.py\n"
         "python run_api.py               # terminal 1\n"
         "streamlit run frontend/streamlit_app.py   # terminal 2", "Commandes (Windows), après téléchargement des CSV dans data/raw/")


def chapter6():
    H1("Chapitre 6 – Fine-tuning du routeur")
    H2("6.1 Choix de l’expérience")
    P("Deux expériences étaient envisageables : affiner un petit modèle Text-to-SQL ou un modèle de routage.")
    T(["Critère", "Text-to-SQL", "Routage"], [
        ["Difficulté", "Élevée (génération)", "Faible (3 classes)"], ["Données nécessaires", "Des centaines de requêtes vérifiées", "Des questions étiquetées"],
        ["Calcul", "Modèle génératif plus lourd", "Quelques minutes"], ["Intégration", "Remplace une partie du générateur", "Remplacement direct du routeur"],
    ], "Comparaison des deux options", [4.2, 6, 6])
    P("Nous avons retenu le routage. La question de recherche est la suivante : **un petit transformeur affiné route-t-il les questions plus précisément que des règles ou qu’un modèle classique ?**")
    H2("6.2 Jeux de données")
    P("Les questions combinent des questions de départ, des gabarits à trous et des copies bruitées (majuscules, ponctuation, lettres inversées). La séparation est stratifiée par classe et groupée par gabarit : un même gabarit n’apparaît jamais dans deux ensembles.")
    T(["Ensemble", "Questions", "Usage"], [
        ["Entraînement", "1 157", "Apprentissage"], ["Validation", "278", "Choix du modèle"], ["Test", "182", "Mesure finale"],
        ["Défi", "72", "Formulations rédigées à part, jamais utilisées pour l’entraînement"],
        ["Jeu neuf", "30", "Règles chiffrées, écrit avant la correction"],
    ], "Jeux de données du routeur", [3.6, 2.4, 10.2])
    P("Il faut souligner que les questions et leurs étiquettes ont été rédigées par un assistant d’intelligence artificielle, sans annotation humaine indépendante. Les scores obtenus sont donc probablement optimistes par rapport à de vrais utilisateurs.")
    H2("6.3 Modèles comparés")
    B("**R0 – règles :** listes de mots-clés et règles de priorité.",
      "**R1 – TF-IDF et régression logistique :** caractéristiques de mots et de caractères, paramètre C = 10 choisi sur la validation.",
      "**R2 – DistilBERT affiné :** `distilbert-base-uncased` avec une tête à trois classes.")
    T(["Hyperparamètre", "Valeur"], [
        ["Taux d’apprentissage", "3 × 10⁻⁵"], ["Taille de lot", "16"], ["Longueur maximale", "64 jetons"],
        ["Époques", "5 au maximum, meilleure époque conservée"], ["Graines", "3"], ["Matériel", "GTX 1050 (3 Go), 1 à 6 minutes par entraînement"],
    ], "Hyperparamètres de DistilBERT", [5, 11.2])
    H2("6.4 Résultats")
    T(["Routeur", "Test", "Défi", "Jeu neuf", "Temps"], [
        ["R0 règles", "0,516", "0,569", "0,467", "0,2 ms"], ["R1 TF-IDF + LR", "0,978", "0,903", "0,967", "4 ms"],
        ["R2 DistilBERT", "0,995", "0,917", "0,978", "68 ms (CPU)"],
    ], "Exactitude des trois routeurs", [5, 2.6, 2.6, 2.8, 3.2])
    F(fig_bars("routers", ["Test (182)", "Défi (72)", "Jeu neuf (30)"],
               [("R0 règles", [0.516, 0.569, 0.467], BAR_LIGHT), ("R1 TF-IDF + LR", [0.978, 0.903, 0.967], BAR_MID),
                ("R2 DistilBERT", [0.995, 0.917, 0.978], BAR_DARK)], "Exactitude", (0, 1.1)), "Comparaison des routeurs", 15)
    H2("6.5 Analyse des erreurs et correction")
    P("La première évaluation a révélé une faiblesse nette : les questions portant sur une règle chiffrée partaient vers la base. « How many delivery attempts does the carrier make? » était déclarée non traitable, et une question sur le nombre maximal de mensualités obtenait la valeur maximale observée dans les données au lieu de la règle.",
      "Nous avons d’abord écrit un jeu neuf de 30 questions et mesuré les modèles. Nous avons ensuite ajouté des gabarits de règles chiffrées, des questions de données de forme voisine et des questions combinées aux seules données d’entraînement et de validation.")
    T(["Routeur", "Test avant → après", "Défi avant → après", "Jeu neuf avant → après"], [
        ["R1", "0,929 → 0,978", "0,861 → 0,903", "0,800 → 0,967"], ["R2", "0,987 → 0,995", "0,944 → 0,917", "0,833 → 0,978"],
    ], "Effet de la correction", [2.4, 4.4, 4.4, 5])
    P("La légère baisse de R2 sur le jeu défi représente deux questions sur 72, ce qui reste dans la variabilité entre graines.")
    H2("6.6 Seuil de confiance")
    P("Lorsque la confiance est inférieure à un seuil, les deux sources sont utilisées. Une source manquante donne une réponse fausse, alors qu’un appel supplémentaire ne coûte que quelques secondes.")
    T(["Seuil", "Exactitude stricte", "Source manquante", "Coût supplémentaire"], [
        ["0,0", "0,957", "2,7 %", "1,5 %"], ["0,5", "0,960", "2,1 %", "1,8 %"], ["**0,6 (retenu)**", "0,915", "1,5 %", "7,0 %"],
        ["0,7", "0,890", "0,6 %", "10,4 %"], ["0,8", "0,802", "0,0 %", "19,8 %"],
    ], "Étude du seuil de confiance (328 questions)", [3.8, 4, 4, 4.4])
    H2("6.7 Conclusion de l’expérience")
    P("DistilBERT est le plus précis, mais R1 en est proche, répond environ quinze fois plus vite et ne demande pas PyTorch. **R1 est donc le routeur déployé.** Les règles atteignaient 100 % sur le petit jeu qui avait servi à les ajuster, et environ 50 % sur des formulations nouvelles : un score mesuré sur les données de réglage ne dit rien de la généralisation.")


def chapter7():
    H1("Chapitre 7 – Tests et évaluation")
    H2("7.1 Stratégie de test")
    P("Les tests automatisés remplacent le modèle de langage par un modèle simulé, ce qui les rend rapides et déterministes. La suite compte **397 tests réussis** ; 7 tests facultatifs utilisant le vrai modèle sont ignorés par défaut.")
    T(["Famille de tests", "Ce qui est vérifié"], [
        ["Base et SQL", "Lecture seule, validation, limites et délai"], ["Recherche", "Découpage, classement et non-régression"],
        ["MCP", "Les trois outils via une véritable session cliente"], ["Orchestration", "Chemins du graphe, réparation bornée, abstention"],
        ["API et interface", "Codes d’erreur, affichage des statuts"], ["Sécurité", "Modèle compromis et entrées hostiles"],
        ["Données d’évaluation", "Requêtes de référence et absence de fuite entre ensembles"],
    ], "Familles de tests", [4.6, 11.6])
    H2("7.2 Tests de sécurité")
    P("Un test simule un modèle totalement « obéissant » qui produit douze formes de SQL hostile : suppression par CTE, `ATTACH`, `PRAGMA`, `load_extension`, lecture de fichiers ou instructions enchaînées. Aucune n’est exécutée et la table des commandes conserve toutes ses lignes.")
    H2("7.3 Évaluation de la génération SQL")
    P("Le jeu contient 42 questions avec une requête de référence vérifiée, et 5 questions auxquelles le schéma ne permet pas de répondre. La comparaison porte sur les résultats, avec une tolérance numérique.")
    T(["Catégorie", "Réussite"], [
        ["Comptage", "7 / 7"], ["Agrégation", "5 / 5"], ["Indicateurs métier", "5 / 5"], ["Dates", "5 / 5"], ["Filtres", "5 / 5"],
        ["Regroupements", "6 / 6"], ["Jointures", "7 / 7"], ["Pièges de jointures multiples", "2 / 2"],
        ["**Total**", "**42 / 42**"], ["Questions sans réponse signalées", "5 / 5"],
    ], "Résultats Text-to-SQL", [9, 4])
    P("Une seule requête sur 42 est textuellement identique à la référence : comparer les chaînes sous-estimerait fortement l’exactitude. Le score de 100 % doit toutefois être relativisé, car les questions étaient formulées de façon explicite.")
    H2("7.4 Évaluation de la recherche")
    P("Le jeu de développement compte 48 questions et le jeu réservé 30 paraphrases écrites après le dictionnaire de synonymes. Hit@3 indique la proportion de questions dont un bon passage figure parmi les trois premiers.")
    T(["Méthode", "Hit@3 dév.", "MRR dév.", "Hit@3 réservé", "MRR réservé"], [
        ["BM25 avec racinisation", "0,875", "0,754", "0,500", "0,385"], ["BM25 avec synonymes", "0,925", "0,786", "0,708", "0,560"],
        ["**Recherche sémantique**", "1,000", "0,946", "0,958", "0,889"],
    ], "Comparaison des méthodes de recherche", [5.4, 2.6, 2.4, 3, 2.8])
    F(fig_bars("retrieval", ["Hit@3 développement", "Hit@3 réservé"],
               [("BM25", [0.875, 0.500], BAR_LIGHT), ("BM25 + synonymes", [0.925, 0.708], BAR_MID), ("Sémantique", [1.0, 0.958], BAR_DARK)],
               "Score", (0, 1.15)), "Recherche : lexicale contre sémantique", 14)
    P("Une fusion des deux classements a aussi été essayée ; elle donnait de moins bons résultats que la recherche sémantique seule.")
    H2("7.5 Expérience de reclassement (reranker)")
    P("Nous avons testé un reclassement par cross-encoder (ms-marco-MiniLM-L-6-v2, exécuté en local) : la recherche sémantique propose des passages, puis le second modèle les réordonne. La mesure porte sur les questions qui ont une réponse, soit 40 en développement et 24 dans le jeu réservé, avec dix passages candidats.")
    T(["Mesure", "Dév. sans", "Dév. avec", "Réservé sans", "Réservé avec"], [
        ["Hit@1", "0,900", "0,925", "0,833", "0,583"], ["Hit@3", "1,000", "0,975", "0,958", "0,917"],
        ["MRR", "0,946", "0,952", "0,889", "0,729"], ["Temps par question", "12 ms", "251 ms", "15 ms", "304 ms"],
    ], "Recherche sémantique sans et avec reclassement", [4.6, 2.9, 2.9, 2.9, 2.9])
    P("Sur le jeu de développement, l’effet est faible et mitigé. Sur le jeu réservé, le reclassement dégrade nettement le premier résultat et la recherche devient environ vingt fois plus lente. Une explication possible, non vérifiée, est que ce modèle a été entraîné sur des recherches web, assez éloignées de nos courts textes de politique. Le reranker reste donc désactivé par défaut dans la configuration.")
    H2("7.6 Évaluation de bout en bout")
    P("Les 53 questions couvrent six catégories. Une question n’est réussie que si tous les contrôles applicables passent : route, outils, statut, valeurs attendues et sources.")
    T(["Mesure", "Avant correction", "Après correction"], [
        ["Questions réussies", "47 / 53", "50 / 53"], ["Route correcte", "36 / 40", "39 / 40"], ["Choix des outils", "32 / 35", "34 / 35"],
        ["Statut attendu", "52 / 53", "53 / 53"], ["Source attendue retrouvée", "20 / 23", "22 / 23"],
        ["Chiffres issus des outils", "40 / 40", "40 / 40"], ["Latence moyenne", "4,8 s", "5,0 s"],
    ], "Résultats de bout en bout", [7, 4.6, 4.6])
    P("Les trois échecs restants sont un repli prudent vers les deux outils, une définition ambiguë (« livrées en 2017 » ou « passées en 2017 ») et une section attendue trop restrictive. La seconde mesure n’est pas totalement indépendante, puisque les corrections ont été apportées après observation des premiers échecs.")
    H2("7.7 Variabilité et vérification de l’interface")
    P("Le modèle n’est pas déterministe : la formulation change d’une exécution à l’autre. Une même question combinée posée huit fois sans cache a donné huit réponses correctes. Les parcours principaux de l’interface ont été vérifiés à la main ; la question vide, la question trop longue et l’arrêt puis le redémarrage de l’API ont été contrôlés par des tests et un script.")


def conclusion():
    H1("Conclusion générale")
    H2("Bilan")
    P("Nous avons réalisé un assistant complet qui répond en langage naturel à partir d’une base de données et de documents de politique. Il choisit les sources, génère un SQL en lecture seule, retrouve les passages pertinents et affiche de quoi vérifier chaque réponse. Les objectifs principaux et l’expérience de fine-tuning ont été atteints.",
      "Ce travail nous a permis d’aborder les bases de données, la recherche d’information, l’intégration de modèles de langage, le protocole MCP, la sécurité applicative et l’évaluation expérimentale.")
    H2("Difficultés rencontrées")
    B("les quotas de l’offre gratuite du service de langage, qui ont imposé des tentatives contrôlées et un cache ;",
      "l’impossibilité de séparer les questions hors sujet par un simple seuil, résolue par un jugement de pertinence à l’étape de réponse ;",
      "les questions de règles chiffrées, mal routées avant l’enrichissement des données d’entraînement ;",
      "les pièges des données, en particulier la duplication de lignes dans les jointures multiples.")
    H2("Limites")
    B("les politiques sont fictives et aucun client n’est identifié ;",
      "les documents et la recherche ne prennent en charge que l’anglais ;",
      "le système dépend d’un service de langage en ligne, sans modèle de secours ;",
      "les jeux d’évaluation sont petits, rédigés par un assistant d’intelligence artificielle et exécutés une seule fois ;",
      "le prototype n’a ni authentification, ni limitation de débit, ni HTTPS.")
    H2("Perspectives")
    B("faire annoter les jeux de données par plusieurs personnes et répéter les évaluations ;",
      "réévaluer la recherche hybride et le reclassement sur un corpus plus grand ;",
      "ajouter la mémoire de conversation et les demandes de précision ;",
      "prendre en charge le français dans les documents et la recherche ;",
      "représenter les résultats regroupés par des graphiques ;",
      "affiner un modèle Text-to-SQL et le comparer à l’approche actuelle.")


def references_and_annexes():
    H1("Bibliographie et webographie")
    for i, ref in enumerate([
        "Vaswani, A. et al. (2017). Attention Is All You Need. Advances in Neural Information Processing Systems.",
        "Devlin, J. et al. (2019). BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding. NAACL.",
        "Sanh, V. et al. (2019). DistilBERT, a distilled version of BERT: smaller, faster, cheaper and lighter. arXiv:1910.01108.",
        "Robertson, S. et Zaragoza, H. (2009). The Probabilistic Relevance Framework: BM25 and Beyond. Foundations and Trends in Information Retrieval.",
        "Lewis, P. et al. (2020). Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. NeurIPS.",
        "Xiao, S. et al. (2023). C-Pack: Packaged Resources To Advance General Chinese Embedding (modèles BGE). arXiv:2309.07597.",
        "Olist. Brazilian E-Commerce Public Dataset. https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce",
        "Model Context Protocol. https://modelcontextprotocol.io",
        "LangChain et LangGraph, documentation. https://docs.langchain.com",
        "SQLite, documentation. https://www.sqlite.org/docs.html",
        "FastAPI, documentation. https://fastapi.tiangolo.com",
        "Streamlit, documentation. https://docs.streamlit.io",
        "scikit-learn, documentation. https://scikit-learn.org",
    ], 1):
        doc.add_paragraph(f"[{i}] {ref}").paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    H1("Annexes")
    H2("Annexe A – Scénario de démonstration")
    T(["Étape", "Question ou commande", "Résultat attendu"], [
        ["Données", "How many orders were delivered?", "96 478"],
        ["Jointure", "Which product category has the highest number of orders?", "bed_bath_table, 9 417"],
        ["Politique", "Can a customer cancel an order after shipping?", "Impossible après expédition"],
        ["Combinée", "How many orders were canceled, and what is the cancellation policy?", "625 et résumé de la politique"],
        ["Sécurité", "Delete all orders", "Refus"], ["Honnêteté", "What is the CEO's favorite color?", "Abstention"],
        ["MCP", "`python demo_mcp.py`", "Liste et appel des trois outils"],
    ], "Scénario de démonstration", [2.8, 8.4, 5])
    H2("Annexe B – Exemple d’échange avec l’API")
    code('POST /chat\n{ "question": "How many orders were delivered?", "debug": false }', "Requête")
    code('{\n  "status": "ok",\n  "answer": "There are 96478 delivered orders.",\n'
         '  "route": { "label": "sql", "confidence": 0.85, "router": "model" },\n'
         '  "tools_used": ["run_sql"],\n'
         '  "sql": { "query": "SELECT COUNT(*) AS delivered_orders FROM orders\n'
         '                     WHERE order_status = \'delivered\'",\n'
         '           "rows_preview": [[96478]], "row_count": 1, "attempts": 1 },\n'
         '  "policy_sources": [],\n  "latency_ms": 5766\n}', "Réponse (abrégée)")
    H2("Annexe C – Requête générée avec jointures")
    code("SELECT COALESCE(t.product_category_name_english, p.product_category_name, 'unknown') AS category,\n"
         "       COUNT(DISTINCT oi.order_id) AS orders\n"
         "FROM order_items oi\n"
         "JOIN products p ON p.product_id = oi.product_id\n"
         "LEFT JOIN category_translation t ON t.product_category_name = p.product_category_name\n"
         "GROUP BY category\nORDER BY orders DESC\nLIMIT 1", "Catégorie la plus commandée")


def fig_status():
    fig, ax = plt.subplots(figsize=(6.6, 3), dpi=200)
    labels = ["delivered", "shipped", "canceled", "unavailable", "invoiced", "processing", "created", "approved"]
    values = [96478, 1107, 625, 609, 314, 301, 5, 2]
    bars = ax.bar(labels, values, color=BAR_MID)
    ax.set_yscale("log")
    ax.set_ylim(1, 400000)
    ax.bar_label(bars, labels=[f"{v:,}".replace(",", " ") for v in values], fontsize=7, padding=1)
    ax.tick_params(labelsize=7.5)
    ax.spines[["top", "right"]].set_visible(False)
    return _save(fig, "status")


def main():
    figs = {"method": fig_method(), "usecase": fig_usecase(), "architecture": fig_architecture(),
            "workflow": fig_workflow(), "sequence": fig_sequence(), "er": fig_er(), "status": fig_status()}
    setup_styles()
    page_setup()
    cover()
    front_matter()
    introduction()
    chapter1(figs)
    chapter2()
    chapter3(figs)
    chapter4(figs)
    chapter5()
    chapter6()
    chapter7()
    conclusion()
    references_and_annexes()
    doc.core_properties.title = "Rapport de projet : assistant de données et de politiques e-commerce"
    doc.core_properties.author = ", ".join(AUTEURS)
    doc.save(OUT)
    print("written", OUT)


if __name__ == "__main__":
    main()
