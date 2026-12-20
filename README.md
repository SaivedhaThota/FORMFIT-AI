# FormFit — AI Workout Coach
### Real-Time Pose Tracking and Exercise-Form Feedback

## 1. Introduction

FormFit is an AI-powered fitness assistance system that uses computer vision to observe a person's body movements during exercise and provide real-time feedback on exercise form.

The system uses a webcam or device camera to capture live video, estimates body landmarks using MediaPipe Pose, and analyzes joint positions and movement patterns. It aims to combine pose visualization, automatic repetition counting, posture assessment, and coaching prompts in one interactive interface.

FormFit is designed to support people exercising independently by making their movements easier to observe and understand.

## 2. Abstract

Many people exercise without continuous access to a personal trainer. During independent workouts, it can be difficult to maintain correct posture, monitor movement consistency, and count repetitions accurately.

FormFit addresses these challenges through a camera-based AI workout assistance system. It processes live video frames using MediaPipe Pose to identify body landmarks. The extracted coordinates are used to calculate joint angles, evaluate body alignment, and recognize exercise movement phases.

Exercise-specific rules analyze these measurements to identify completed repetitions and provide immediate form-related feedback. The application aims to display a live skeleton overlay, repetition count, form indicators, and short coaching prompts.

The basic system uses geometric calculations and rule-based movement analysis rather than requiring a large pre-collected exercise dataset.

## 3. Problem Statement

People performing exercises independently may experience difficulties such as:

- Limited ability to monitor their posture while exercising.
- Incorrect or inconsistent exercise movements.
- Difficulty counting repetitions manually.
- Delayed identification of posture and alignment problems.
- Lack of immediate exercise-specific guidance.

FormFit aims to address these problems by interpreting body movements through computer vision and presenting understandable feedback during workouts.

## 4. Proposed Solution

FormFit combines human pose estimation, geometric movement analysis, exercise logic, and a visual interface.

The system follows five main stages:

1. **Capture:** Obtain live video frames from a webcam or device camera.
2. **Pose Estimation:** Detect body landmarks using MediaPipe Pose.
3. **Movement Analysis:** Calculate joint angles, distances, and body alignment.
4. **Exercise Recognition:** Track movement phases and identify completed repetitions.
5. **Feedback:** Display repetition counts, form indicators, and coaching prompts.

## 5. Aim and Objectives

The main aim is to develop an AI-assisted workout system that helps users understand and monitor their exercise movements.

Objectives:

- Detect and track human body landmarks in real time.
- Extract body joint coordinates from camera frames.
- Calculate joint angles and relative landmark positions.
- Identify movement phases for supported exercises.
- Automatically count completed repetitions.
- Detect configured exercise-form conditions.
- Provide immediate and understandable feedback.
- Display workout progress through an interactive interface.

## 6. System Architecture

The overall system follows this processing pipeline:

```text
       Webcam / Device Camera
                 |
                 v
          Video Frame Input
                 |
                 v
        MediaPipe Pose Estimation
                 |
                 v
        Body Landmark Extraction
                 |
                 v
        Landmark Processing
                 |
                 v
         Joint Angle Analysis
                 |
                 v
         Exercise Logic
                 |
          +------+------+
          |             |
          v             v
      Rep Counter   Form Assessment
          |             |
          +------+------+
                 |
                 v
          Feedback System
                 |
                 v
        User Interface / Dashboard
```

### Main System Components

**Camera Input:** Captures the user's movements through a webcam or device camera.

**Pose Estimation:** Uses MediaPipe Pose to estimate human body landmarks.

**Landmark Processing:** Validates landmark visibility and prepares coordinates for movement analysis.

**Movement Analysis:** Calculates joint angles, distances, alignment, and movement phases.

**Exercise Logic:** Applies exercise-specific rules to interpret movements.

**Repetition Counter:** Identifies completed movement sequences and updates repetition counts.

**Form Assessment:** Evaluates configured posture conditions and generates feedback.

**User Interface:** Displays the camera feed, skeleton overlay, repetition count, form indicators, and coaching prompts.

## 7. Proposed AI/ML Methodology

### Human Pose Estimation

MediaPipe Pose identifies 33 human body landmarks from an input image or video frame.

Each landmark provides coordinate information that can be used to understand body position and movement.

### Geometric Joint Analysis

Selected landmarks are used to calculate joint angles and relative positions.

For example, squat assessment may consider the hip, knee, and ankle positions to evaluate knee and hip movement.

### Finite-State Movement Tracking

Exercise movements can be divided into phases such as:

- Starting position
- Active movement
- Return to starting position

Tracking transitions between these phases helps recognize completed repetitions and reduce accidental double counting.

### Temporal Smoothing

Pose estimates may fluctuate between frames. Temporal smoothing or requiring a condition to persist across multiple frames can improve the stability of repetition counting and feedback.

## 8. Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.10.0 | Application and pose-processing development |
| MediaPipe Pose | Human body landmark estimation |
| OpenCV | Webcam access and image processing |
| NumPy | Numerical and array operations |
| HTML | Interface structure |
| CSS | Interface styling |
| JavaScript | Interface interactions |
| React (planned interface option) | Interactive workout dashboard |
| JSON | Landmark and structured data exchange |

The final application architecture may use Python or JavaScript for different processing and integration components.

## 9. Functional Modules

| Module | Responsibility |
|---|---|
| Camera Input | Capture live video frames |
| Pose Detection | Detect body landmarks |
| Landmark Processing | Validate coordinates and prepare movement measurements |
| Movement Analysis | Calculate joint angles and alignment |
| Exercise Logic | Interpret exercise movement phases |
| Repetition Counter | Count completed repetitions |
| Form Assessment | Identify configured form conditions |
| Feedback System | Generate coaching cues |
| User Interface | Display workout information and progress |

## 10. Project Workflow

1. The user opens the FormFit application.
2. The application accesses the webcam or device camera.
3. Live video frames are captured.
4. MediaPipe Pose estimates the body landmarks.
5. Landmark coordinates are extracted and processed.
6. Joint angles and relative body positions are calculated.
7. Exercise-specific logic analyzes movement phases.
8. Completed repetitions are counted.
9. Configured form conditions are evaluated.
10. The interface displays updated workout information and feedback.

## 11. Expected Results and Outputs

The completed system aims to provide:

- Live camera-based workout monitoring.
- Real-time body landmark visualization.
- A skeleton overlay that follows body movement.
- Automatic repetition counting for supported exercises.
- Exercise-form indicators.
- Short and understandable coaching prompts.
- A consolidated workout dashboard.
- Optional session-level summaries of repetitions and feedback events.

## 12. Evaluation and Quality Measures

The system can be evaluated using the following measures:

- **Landmark Detection:** Ability to detect and track visible body landmarks.
- **Coordinate Stability:** Consistency of landmark positions across frames.
- **Angle Calculation:** Correctness of calculated joint angles.
- **Repetition Counting:** Accuracy of completed repetition counts.
- **Form Assessment:** Consistency of configured form-condition detection.
- **Feedback Responsiveness:** Time taken to update feedback.
- **System Performance:** Real-time processing and interface responsiveness.

## 13. Applications and Benefits

- Home fitness and independent workouts.
- Beginner exercise guidance.
- Interactive fitness demonstrations.
- Exercise learning and posture awareness.
- Personal workout progress monitoring.

## 14. Limitations and Responsible Use

FormFit has certain limitations:

- Poor lighting and camera placement can affect pose estimation.
- Loose clothing and body occlusion may reduce landmark visibility.
- Two-dimensional camera views may not capture every aspect of three-dimensional movement.
- Fixed angle thresholds may not suit every person's body proportions or mobility.
- Pose estimation errors may lead to incorrect repetition counts or feedback.

FormFit is intended as a fitness-support tool. It is not a replacement for a qualified fitness trainer or medical professional and cannot diagnose injuries or guarantee exercise safety.

Users should stop exercising if they experience pain or discomfort and seek qualified guidance where appropriate.

## 15. Future Enhancements

Possible future improvements include:

- Support for additional exercises.
- Personalized movement calibration.
- Improved temporal pose tracking.
- Session history and workout progress visualization.
- Optional exercise-type recognition.
- Mobile-friendly performance and accessibility improvements.

## 16. Installation and Setup

### Prerequisites

- Python 3.10.0
- Webcam or camera-enabled device
- Git
- Visual Studio Code or another Python IDE

### Clone the Repository

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd FORMFIT-AI
```

### Create a Virtual Environment

```bash
python3.10 -m venv venv
```

Activate it on macOS:

```bash
source venv/bin/activate
```

### Install Dependencies

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Run the Pose Detection Module

```bash
python main.py
```

The current pose-detection implementation opens the webcam, detects body landmarks, and displays a pose visualization.

The application also displays the selected exercise, its movement phase, and the number of completed repetitions. The repetition counter requires a complete movement cycle before incrementing and resets when an exercise is selected.

On Windows, run the application with Python 3.10 using:

```powershell
py -3.10 main.py
```

Run the repetition-counter tests with:

```powershell
py -3.10 -m unittest -v test_repetition_counter.py
```

- Press **S** to save landmark coordinates.
- Press **Q** to exit.

The extracted coordinates are saved in:

```text
output/landmarks.json
```

### Running the web app

The web dashboard guides a full workout: choose an exercise and a rep target, get into position, follow live coaching, and review a session summary that can be downloaded (JSON) or saved as a PDF. It works offline.

1. Activate the virtual environment (Windows PowerShell):

   ```powershell
   .\venv\Scripts\Activate.ps1
   ```

2. Install the dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

3. **Close `main.py` first.** Only one program can use the webcam at a time.

4. Start the server from the project folder:

   ```powershell
   python app.py
   ```

   To use a different camera, run `python app.py --camera 1` (or set `FORMFIT_CAMERA=1`).

5. Open http://127.0.0.1:5000 in your browser, choose an exercise and press **Start**. Step back until your whole body fits the outline, and the countdown begins by itself. Press **End session** to see the summary, and press **Ctrl+C** in the terminal to stop the server and release the camera.

Keyboard shortcuts: `1`-`4` choose exercise, `Space` start / pause, `R` restart the set, `M` mute the voice coach, `F` fullscreen presentation mode, `Esc` end the session, `?` help.

Screenshots are in `docs/screenshots/`. They show a drawn athlete instead of a real person: the camera image and body landmarks are simulated, while the rep counting, form feedback and dashboard are the real ones. To run the dashboard this way without a webcam, use `python tools/simulated_athlete.py` and open http://127.0.0.1:5001.

Run all tests (no webcam needed):

```powershell
python -m pytest -v
```

`main.py` still works as a fallback OpenCV demo, and shows form feedback for all four exercises as well.

## 17. Project Structure

```text
FORMFIT-AI/
│
├── models/
│   └── pose_landmarker_lite.task
│
├── pose_detection/
│   ├── __init__.py
│   ├── pose_detector.py
│   ├── landmark_extractor.py
│   └── webcam.py
│
├── output/
│   └── landmarks.json
│
├── main.py
├── repetition_counter.py
├── test_repetition_counter.py
├── requirements.txt
├── README.md
└── .gitignore
```

Additional modules for movement analysis, exercise logic, repetition counting, feedback, and the user interface can be integrated as development progresses.

## 18. Team Development and Compatibility

To avoid dependency and compatibility issues, all team members should use:

**Python 3.10.0**

Team members should pull the latest changes before starting integration work.

```bash
git pull origin main
```

Each module should follow a consistent input/output structure so that the components can communicate effectively.

## 19. Conclusion

FormFit — AI Workout Coach combines computer vision and movement analysis to make exercise monitoring more interactive and understandable.

By converting camera frames into body landmarks, interpreting joint geometry, tracking repetition phases, and presenting concise coaching cues, the system aims to support users during independent workouts.

The project demonstrates how AI-assisted pose tracking can help improve movement awareness and make everyday fitness practice more engaging.

---

**Project:** FormFit — AI Workout Coach  
**Category:** Artificial Intelligence / Machine Learning / Computer Vision  
**Primary Language:** Python  
**Pose Estimation:** MediaPipe Pose  
**Supported Input:** Webcam / Device Camera  
**Python Version:** 3.10.0
