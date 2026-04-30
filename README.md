# Fraud Detection System

A full-stack AI-powered fraud detection web application built with **Django** and **Machine Learning**. The system analyzes financial transactions in real-time and flags potentially fraudulent activity using trained ML models.

---

## Overview

This project combines a Django web backend with machine learning models to detect fraud in credit card and e-commerce transactions. It supports live stream analysis, analyst dashboards, and model management.

---

## Features

- Real-time transaction fraud detection
- Multiple ML models trained on credit card & e-commerce datasets
- Analyst dashboard with transaction history and fraud reports
- Live stream transaction monitoring
- Model management (upload, switch, evaluate models)
- User authentication and role-based access

---

## Tech Stack

| Layer | Technology |
|-------|------------|
| Backend | Django (Python) |
| ML | scikit-learn, pandas, numpy |
| Database | SQLite3 |
| Frontend | HTML5, CSS3, JavaScript |
| Templates | Django Templates |
| Storage | Local media storage |

---

## Project Structure

```
fraud_detection_project/
├── fraud_app/
│   ├── ml/                  # Machine learning logic
│   ├── services/            # Business logic & fraud detection services
│   ├── templates/           # HTML templates
│   ├── templatetags/        # Custom Django template tags
│   ├── models.py            # Database models
│   ├── views.py             # App views
│   ├── urls.py              # App URL routing
│   ├── forms.py             # Django forms
│   └── live_stream.py       # Live transaction stream handler
├── fraud_detection_project/
│   ├── settings.py          # Django settings
│   ├── urls.py              # Root URL configuration
│   └── wsgi.py
├── media/                   # Uploaded datasets & trained models (not tracked)
├── requirements.txt
└── manage.py
```

---

## Setup & Installation

### 1. Clone the repository

```bash
git clone https://github.com/widxgohan/Fraud_detection_system.git
cd Fraud_detection_system
```

### 2. Create a virtual environment

```bash
python -m venv venv
source venv/bin/activate        # On Windows: venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Apply database migrations

```bash
python manage.py migrate
```

### 5. Create a superuser (admin access)

```bash
python manage.py createsuperuser
```

### 6. Run the development server

```bash
python manage.py runserver
```

Visit `http://127.0.0.1:8000` in your browser.

---

## Dataset & Models

> **Note:** The dataset files and trained model files are **not included** in this repository due to GitHub's file size limits (files exceeded 100MB–459MB).

To use this project fully, you will need to:

1. Provide your own credit card transaction dataset (CSV format)
2. Place it in `media/datasets/`
3. Train models via the app's model management interface, or place pre-trained `.joblib` model files in `media/models/`

Recommended dataset: [Kaggle - Credit Card Fraud Detection](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud)

---

## Machine Learning

The ML pipeline includes:

- **Data preprocessing** — feature scaling, handling class imbalance
- **Model training** — supports multiple algorithms (Logistic Regression, Random Forest, etc.)
- **Model persistence** — models saved as `.joblib` files
- **Real-time inference** — transactions scored on submission

---

## Author

**Walid Elkarch** — [@widxgohan](https://github.com/widxgohan)

- 3rd year Engineering student at EMSI
- Passionate about AI, Data Analytics & Machine Learning
- [LinkedIn](https://www.linkedin.com/in/el-karch-walid-37344b375/)

---

## License

This project is open source and available under the [MIT License](https://opensource.org/licenses/MIT).
