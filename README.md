# QAWAM | قَوام

### Your AI-Powered Personal Fitness Coach

## Overview

**QAWAM (قَوام)** is an AI-powered web-based fitness and wellness platform developed as a Computer Science graduation project at Jubail University College.

QAWAM aims to make personalized fitness more accessible by combining artificial intelligence, computer vision, personalized workout planning, and nutrition tracking into a single interactive platform.

The system enables users to exercise using their device's camera, receive real-time posture feedback, track their progress, and manage their fitness and nutritional goals without requiring expensive equipment or a personal trainer.

## Live Demo

**Experience QAWAM:** [https://qawam-render.onrender.com/](https://qawam-render.onrender.com/)

Please note that the initial loading time may be longer when the hosting service is inactive.

## Key Features

### Real-Time AI Workout Coaching

- Camera-based human pose detection using MediaPipe.
- Real-time exercise posture correction.
- Automatic repetition counting.
- Support for 12 exercises.
- Visual and audio feedback during workout sessions.
- Real-time posture performance indicator.

### Personalized Fitness Plans

- Customized workout plans based on user information and fitness goals.
- Exercise recommendations based on fitness level.
- BMI, BMR, and TDEE calculations.
- Personalized calorie, macronutrient, and water intake recommendations.

### Nutrition and Wellness Tracking

- Food database containing over 6,700 food items.
- Barcode scanning powered by Open Food Facts.
- Daily calorie and macronutrient tracking.
- Custom meal logging.
- Water intake monitoring.
- Weight tracking and progress visualization.

### Qawam Mirror — Body Visualization and Estimation

- Visual representation of the user's current, projected, and target body profiles.
- Estimated body composition metrics, including weight, BMI, body fat percentage, fat mass, and lean mass.
- Interactive timeline for exploring potential body changes.
- Estimations based on body measurements, calorie intake, activity data, and fitness goals.
- Visual motivation to encourage long-term consistency.

Body visualizations represent estimates rather than exact predictions of physical changes.

### AI Fitness Assistant

- Interactive AI-powered fitness and nutrition chatbot.
- Personalized responses based on user information.
- Arabic and English language support.
- Guidance on exercise, nutrition, and wellness.

### Progress and Motivation

- Workout history.
- Session performance reports.
- Interactive progress dashboard.
- Daily activity tracking.
- Streak system to encourage consistency and motivation.

### Security and Privacy

- Email verification using one-time passwords (OTP).
- Secure password hashing.
- Email-based password recovery.
- Password-protected account deletion.
- OTP expiration and verification attempt limits.
- Environment-based secret management.
- Workout camera footage is not stored by the application.

## Technology Stack

| Category | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, Flask |
| Computer Vision | MediaPipe Pose Landmarker |
| Artificial Intelligence | Google Gemini API |
| Local Database | SQLite |
| Production Database | PostgreSQL (Neon) |
| Cloud Database Hosting | Neon |
| Email Verification | Brevo HTTPS API |
| Nutrition Data | USDA Food Data, Open Food Facts |
| Application Hosting | Render |
| Production Web Server | Gunicorn |
| Version Control | Git & GitHub |

## System Architecture

QAWAM follows a client-server architecture that integrates browser-based computer vision with backend services and external APIs.

```mermaid
flowchart TD
    A[User] --> B[Web Interface]
    B --> C[MediaPipe Pose Detection]
    C --> D[Real-Time Workout Feedback]
    B --> E[Flask Backend]
    E --> F[Database]
    F --> J[SQLite - Local Development]
    F --> K[Neon PostgreSQL - Production]
    E --> G[Gemini AI API]
    E --> H[Brevo HTTPS API]
    E --> I[Open Food Facts API]
```

Pose estimation is performed directly in the browser using MediaPipe, while the Flask backend manages authentication, personalized plans, user information, workout sessions, nutrition records, and external API integrations.

The database configuration depends on the execution environment, allowing the system to support both local development and cloud deployment.

## Project Structure

```text
QAWAM-Render/
├── app.py
├── coach_ai.py
├── database.py
├── fitness.py
├── foods.py
├── check_gemini.py
├── seed_demo.py
├── requirements.txt
├── render.yaml
├── .gitignore
├── data/
├── static/
├── templates/
└── README.md
```

| File or Directory | Description |
|---|---|
| app.py | Main Flask application and backend routes |
| coach_ai.py | AI fitness assistant and Gemini integration |
| database.py | Database connection and compatibility management |
| fitness.py | Fitness calculations and personalized recommendations |
| foods.py | Food database and nutrition-related functionality |
| check_gemini.py | Gemini API connectivity testing |
| seed_demo.py | Local demonstration data generation |
| requirements.txt | Python dependencies |
| render.yaml | Render deployment configuration |
| data/ | Supporting datasets |
| static/ | CSS, JavaScript, and static assets |
| templates/ | HTML templates and user interfaces |

## Installation and Local Setup

### Prerequisites

- Python 3
- Git
- A modern web browser
- A camera for real-time workout features
- Internet access for external API services

### 1. Clone the Repository

```bash
git clone https://github.com/robagm/QAWAM-Render.git
cd QAWAM-Render
```

### 2. Create a Virtual Environment

```bash
python -m venv .venv
```

Windows:

```bash
.venv\Scripts\activate
```

macOS or Linux:

```bash
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file in the project's root directory and configure the required variables:

```env
SECRET_KEY=your_secure_random_secret
GEMINI_API_KEY=your_gemini_api_key
BREVO_API_KEY=your_brevo_api_key
BREVO_SENDER_EMAIL=your_verified_sender_email
BREVO_SENDER_NAME=Qawam
```

A secure secret key can be generated using:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

For a hosted PostgreSQL database, configure:

```env
DATABASE_URL=your_database_connection_url
```

Local installations can use SQLite when `DATABASE_URL` is not configured.

A valid Brevo API key and verified sender email are required for email verification and password recovery. A valid Gemini API key is required for Gemini-powered chatbot responses.

**Never commit real API keys, database credentials, secret keys, or the `.env` file to GitHub.**

### 5. Run the Application

```bash
python app.py
```

Open the following address in your browser:

```text
http://127.0.0.1:5000
```

Camera access requires localhost or a secure HTTPS connection.

## Deployment

QAWAM is deployed on Render and uses Neon PostgreSQL as its cloud-hosted production database to support persistent user data storage.

The repository includes a `render.yaml` configuration file for deployment.

Production credentials, database connection details, and API keys are managed separately through environment variables and are not intended to be stored in the public source code.

## Post-Development and Deployment Updates

The final graduation project report documents QAWAM's original development, system design, implementation, and testing.

To support cloud deployment on Render, several technical enhancements were introduced to improve deployment compatibility, reliability, and data persistence while preserving the project's core functionality and objectives.

### Database Management

**Original Implementation:** SQLite.

**Production Implementation:** Neon PostgreSQL.

During the development and testing phases, QAWAM used SQLite as its local database.

For cloud deployment on Render, Neon PostgreSQL was integrated to support persistent data storage across application restarts and redeployments.

The current implementation supports both SQLite for local development and PostgreSQL for production deployment.

### Email Verification (OTP)

**Original Implementation:** SMTP-based email delivery.

**Production Implementation:** Brevo HTTPS API.

The email delivery mechanism was updated to improve compatibility with cloud hosting environments.

This enhancement changes the method used to deliver verification emails while maintaining the core OTP functionality, including email verification, password recovery, code expiration, and verification attempt limits.

### Implementation Comparison

| Component | Original Implementation | Current Cloud Implementation |
|---|---|---|
| Database | SQLite | Neon PostgreSQL |
| Data Storage | Local database file | Cloud-hosted database |
| OTP Email Delivery | SMTP | Brevo HTTPS API |
| Application Environment | Local development | Render cloud hosting |
| Web Server | Flask development server | Gunicorn |
| Configuration | Local environment variables | Render environment variables |

These updates represent deployment-related technical enhancements rather than changes to the fundamental system design, project scope, or functional requirements documented in the final graduation project report.

## Main Interfaces

The platform includes the following main interfaces:

- Authentication and email verification.
- User profile and fitness goal configuration.
- Personalized fitness dashboard.
- Workout plans.
- Real-time AI workout coaching.
- Nutrition and calorie tracking.
- Barcode-based food lookup.
- Water and weight tracking.
- Qawam Mirror — Body Visualization and Estimation.
- AI fitness assistant.
- Workout history and progress reports.

## Privacy and Data Protection

QAWAM is designed with user privacy in mind.

- Camera-based pose estimation is performed in the user's browser.
- Workout camera footage is not stored by the application.
- Passwords are stored as secure hashes rather than plain text.
- Email verification codes have limited validity and verification attempts.
- Users can delete their accounts through password-protected account deletion.
- Production credentials are managed through environment variables.
- User records are stored in the configured database rather than being included in the public source code.

## Future Enhancements

- Expanded exercise library.
- Improved posture recognition and feedback.
- Enhanced Qawam Mirror body visualization and estimation.
- More personalized fitness and nutrition recommendations.
- Expanded food database.
- Mobile application support.
- Integration with wearable fitness devices.

## Academic Project

| Category | Details |
|---|---|
| Project Name | QAWAM — AI-Powered Personal Fitness Coach |
| Project Type | Graduation Project |
| Major | Computer Science |
| Institution | Jubail University College |
| Academic Year | 2026 |
| Supervisor | Dr. Bassma AlDahlan |

## Project Team

QAWAM was collaboratively developed by a team of Computer Science students at Jubail University College.

- [Roba Alghamdi](https://github.com/robagm)
- [Nadeen Almohammedali](https://github.com/nade2n)
- [Reema Alghamdi](https://github.com/Reema14gh)
- [Fajr Albuainain](https://github.com/FajrAE)

## Acknowledgments

Special thanks to our project supervisor, Dr. Bassma AlDahlan, for her valuable guidance, encouragement, and continuous support throughout the development of QAWAM.

We also acknowledge the dedication, collaboration, and contributions of every team member who helped bring this project to life.

QAWAM represents our collective efforts to apply computer science, artificial intelligence, and software engineering principles to a practical real-world challenge.

## Disclaimer

QAWAM is an academic fitness and wellness project designed for educational and general informational purposes.

Its fitness recommendations, nutritional calculations, body composition metrics, and body visualizations are estimates and should not be considered a substitute for professional medical, nutritional, or fitness advice.

---

**QAWAM | قَوام**

*Your goals. Your pace. Your AI-powered coach.*

Developed with passion for artificial intelligence, technology, fitness, and healthier lifestyles.
