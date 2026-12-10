"""Structured skills + job-role catalogue (the 'structured skills / role data' of the project plan).

Skill scores are 0-100 proficiency. For every role: skill -> (required_level, importance_weight 1-3).
"""

SKILLS = {
    "python": ("Python", "Programming"),
    "sql": ("SQL & Databases", "Data"),
    "statistics": ("Statistics", "Data"),
    "machine_learning": ("Machine Learning", "AI"),
    "deep_learning": ("Deep Learning", "AI"),
    "nlp_genai": ("NLP & GenAI", "AI"),
    "data_visualization": ("Data Visualization", "Data"),
    "excel_powerbi": ("Excel & Power BI", "Data"),
    "javascript_react": ("JavaScript & React", "Programming"),
    "backend_apis": ("Backend & APIs", "Programming"),
    "cloud_deployment": ("Cloud & Deployment", "Engineering"),
    "git_version_control": ("Git & Version Control", "Engineering"),
    "dsa_problem_solving": ("DSA & Problem Solving", "Programming"),
    "communication": ("Communication", "Professional"),
}
SKILL_KEYS = list(SKILLS)

# Typical entry level per course (used by the synthetic data generator)
COURSE_BASE = {
    "Data Science & AI": dict(python=62, sql=50, statistics=58, machine_learning=52, deep_learning=35, nlp_genai=32,
                              data_visualization=50, excel_powerbi=35, javascript_react=12, backend_apis=22,
                              cloud_deployment=25, git_version_control=40, dsa_problem_solving=38, communication=48),
    "Data Analytics": dict(python=45, sql=62, statistics=50, machine_learning=25, deep_learning=10, nlp_genai=10,
                           data_visualization=62, excel_powerbi=65, javascript_react=10, backend_apis=12,
                           cloud_deployment=15, git_version_control=30, dsa_problem_solving=25, communication=55),
    "Full Stack Development": dict(python=40, sql=48, statistics=15, machine_learning=8, deep_learning=5, nlp_genai=5,
                                   data_visualization=25, excel_powerbi=20, javascript_react=65, backend_apis=60,
                                   cloud_deployment=40, git_version_control=55, dsa_problem_solving=45, communication=48),
    "AI & GenAI Engineering": dict(python=65, sql=40, statistics=45, machine_learning=55, deep_learning=52,
                                   nlp_genai=55, data_visualization=35, excel_powerbi=15, javascript_react=20,
                                   backend_apis=40, cloud_deployment=40, git_version_control=48,
                                   dsa_problem_solving=40, communication=45),
}

ROLES = {
    "Data Analyst": {
        "description": "Turns business data into dashboards and insights.",
        "skills": {"sql": (70, 3), "excel_powerbi": (70, 3), "data_visualization": (70, 3), "statistics": (55, 2),
                   "python": (55, 2), "communication": (65, 2), "git_version_control": (30, 1)},
        "project": "Build a Power BI / React dashboard on a public sales dataset with 5 KPIs and a written insight memo.",
    },
    "Data Scientist": {
        "description": "Builds statistical and ML models that answer business questions.",
        "skills": {"python": (75, 3), "statistics": (70, 3), "machine_learning": (70, 3), "sql": (60, 2),
                   "data_visualization": (60, 2), "communication": (60, 2), "git_version_control": (45, 1),
                   "nlp_genai": (40, 1)},
        "project": "End-to-end churn prediction: EDA, feature engineering, model comparison, and an explained report.",
    },
    "ML Engineer": {
        "description": "Productionises ML models as reliable services.",
        "skills": {"python": (78, 3), "machine_learning": (75, 3), "deep_learning": (60, 2), "cloud_deployment": (60, 2),
                   "backend_apis": (55, 2), "git_version_control": (60, 2), "dsa_problem_solving": (55, 1),
                   "statistics": (55, 1)},
        "project": "Serve a trained model behind a FastAPI endpoint, containerise it with Docker and add monitoring.",
    },
    "AI / GenAI Engineer": {
        "description": "Builds LLM-powered applications (RAG, agents, assistants).",
        "skills": {"python": (75, 3), "nlp_genai": (72, 3), "deep_learning": (60, 2), "backend_apis": (60, 2),
                   "machine_learning": (60, 2), "cloud_deployment": (55, 1), "git_version_control": (55, 1),
                   "communication": (55, 1)},
        "project": "Build a RAG chatbot over your own documents with citations, evaluation prompts and a simple UI.",
    },
    "Full Stack Developer": {
        "description": "Builds complete web applications, front end to database.",
        "skills": {"javascript_react": (75, 3), "backend_apis": (70, 3), "sql": (60, 2), "git_version_control": (65, 2),
                   "dsa_problem_solving": (55, 2), "cloud_deployment": (50, 1), "communication": (55, 1)},
        "project": "Ship a CRUD app with auth, React front end, REST API and a relational database, deployed online.",
    },
    "Backend Developer": {
        "description": "Designs APIs, databases and server-side logic.",
        "skills": {"backend_apis": (75, 3), "sql": (70, 3), "python": (65, 2), "dsa_problem_solving": (65, 2),
                   "git_version_control": (65, 2), "cloud_deployment": (55, 2)},
        "project": "Design a REST API with JWT auth, pagination, caching and automated tests; deploy it with CI.",
    },
    "Business Analyst": {
        "description": "Bridges business needs and data with clear communication.",
        "skills": {"sql": (60, 2), "excel_powerbi": (70, 3), "data_visualization": (60, 2), "communication": (75, 3),
                   "statistics": (45, 1)},
        "project": "Write a requirements document and KPI dashboard for a fictional product launch.",
    },
    "Data Engineer": {
        "description": "Builds the pipelines and warehouses analysts and models depend on.",
        "skills": {"python": (72, 3), "sql": (78, 3), "cloud_deployment": (62, 2), "backend_apis": (50, 1),
                   "git_version_control": (60, 1), "dsa_problem_solving": (50, 1)},
        "project": "Build an ETL pipeline from a public API to a MySQL/PostgreSQL warehouse with scheduling and data checks.",
    },
}

# What to study + what to build for each skill (used by recommendations and the assistant)
RESOURCES = {
    "python": (["Python fundamentals & OOP", "Pandas/NumPy for data wrangling", "Writing tests with pytest"],
               "Automate a data-cleaning script and publish it on GitHub."),
    "sql": (["Joins, subqueries and window functions", "Query optimisation & indexing", "Schema design / normalisation"],
            "Analyse a 100k-row sales database using only SQL and document 10 insights."),
    "statistics": (["Descriptive stats & distributions", "Hypothesis testing & confidence intervals", "Regression basics"],
                   "Run an A/B test analysis on a sample dataset and explain the result in plain language."),
    "machine_learning": (["Supervised learning workflow", "Cross-validation & metrics", "Feature engineering"],
                         "Compare 3 models on a Kaggle tabular problem and report CV results."),
    "deep_learning": (["Neural network basics (PyTorch/Keras)", "CNNs for images", "Transfer learning"],
                      "Fine-tune a pre-trained CNN on a small image dataset."),
    "nlp_genai": (["Text preprocessing & embeddings", "Prompt engineering patterns", "RAG & evaluation"],
                  "Build a document Q&A bot with retrieval and evaluate answer quality."),
    "data_visualization": (["Chart selection & storytelling", "Matplotlib/Seaborn/Plotly", "Dashboard design"],
                           "Recreate a published news chart and improve it."),
    "excel_powerbi": (["Pivot tables & lookups", "Power Query & DAX basics", "Dashboard interactivity"],
                      "Build a 1-page executive dashboard with slicers and 5 KPIs."),
    "javascript_react": (["Modern JavaScript (ES6+)", "React components, hooks & state", "Routing & API calls"],
                         "Build a task manager SPA that talks to a REST API."),
    "backend_apis": (["REST design & status codes", "Authentication (JWT)", "FastAPI/Django + ORM"],
                     "Build a CRUD API with auth and Swagger docs."),
    "cloud_deployment": (["Docker basics", "CI/CD with GitHub Actions", "Deploying to a cloud VM / PaaS"],
                         "Containerise and deploy one of your projects with a public URL."),
    "git_version_control": (["Branching & pull requests", "Resolving merge conflicts", "Clean commit history"],
                            "Contribute a small fix to an open-source repository."),
    "dsa_problem_solving": (["Arrays, hashing, two pointers", "Trees, graphs & recursion", "Complexity analysis"],
                            "Solve 30 curated problems and write up your approach for 5 of them."),
    "communication": (["Structuring answers (STAR method)", "Presenting technical work", "Written communication"],
                      "Record a 5-minute walkthrough of your best project and get feedback."),
}

# Default target role for each course (students can change it in the UI)
COURSE_TARGET = {
    "Data Science & AI": "Data Scientist",
    "Data Analytics": "Data Analyst",
    "Full Stack Development": "Full Stack Developer",
    "AI & GenAI Engineering": "AI / GenAI Engineer",
}
