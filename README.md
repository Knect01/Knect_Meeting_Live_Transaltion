# Knect - Real-Time Translation Meeting App

Knect is a real-time voice translation application for virtual meetings. It allows participants to speak in their native language, and have their speech transcribed, translated, and synthesized into another language for all participants in the room.

This project integrates a web-based video conferencing interface with a powerful backend translation bot, leveraging real-time communication, speech-to-text, machine translation, and text-to-speech technologies.

![LiveKit Meet screenshot](./meet/.github/assets/livekit-meet.jpg)

## Features

- **Real-Time Video/Audio Conferencing**: Built on top of [LiveKit](https://livekit.io/) for high-quality, low-latency video and audio.
- **Speech-to-Speech Translation**: A backend bot joins the meeting to perform live translation.
- **Multi-Language Support**: Supports multiple languages for transcription and translation, including English, Spanish, French, and Hindi (extendable via Vosk models).
- **Dynamic Configuration**: Users can select their input language, desired output language, and translation voice gender directly from the meeting UI.
- **macOS Integration**: The translation bot is optimized for macOS, using the native `say` command for high-quality text-to-speech synthesis.

## Technology Stack

- **Frontend (`/meet`)**:
  - **Framework**: [Next.js](https://nextjs.org/) (React) with TypeScript
  - **Real-Time Client**: `livekit-client`, `@livekit/components-react`
  - **Package Manager**: `pnpm`

- **Backend (`/backend`)**:
  - **Language**: Python
  - **Real-Time Client**: `livekit-sdk`
  - **Speech-to-Text (ASR)**: [Vosk](https://alphacephei.com/vosk/)
  - **Audio I/O**: `sounddevice`, `numpy`
  - **Translation**: `LibreTranslate` (via `translation.py`)

## Setup and Installation

This project consists of two main parts: the Next.js frontend and the Python backend bot. Both must be running simultaneously.

### Prerequisites

1.  **Node.js and pnpm**: The frontend requires Node.js (v18 or higher) and `pnpm`.
2.  **Python**: The backend requires Python (3.9+).
3.  **LiveKit Server**: A running LiveKit instance. The easiest way is to use [LiveKit Cloud](https://cloud.livekit.io/) or run it locally via Docker.
    ```bash
    docker run --rm -it -p 7880:7880 -p 7881:7881 livekit/livekit-server --dev
    ```
4.  **Virtual Audio Device (macOS)**: The backend bot requires a virtual audio cable to route translated audio. A good option is [VB-CABLE](https://vb-audio.com/Cable/).
    - After installation, you should have a "VB-Cable" device available in your Sound settings.

### 1. Frontend Setup (`/meet`)

The frontend is a Next.js application that serves the meeting interface.

```bash
# Navigate to the meet directory
cd meet

# Install dependencies using pnpm
pnpm install

# Create a local environment file
cp .env.example .env.local
```

Next, edit the `.env.local` file to add your LiveKit credentials. If you are running LiveKit locally with the `--dev` flag, the default values are:

```.env
# .env.local

# If you are using LiveKit Cloud, the API key and secret can be generated from the Cloud Dashboard.
LIVEKIT_API_KEY=devkey
LIVEKIT_API_SECRET=secret

# URL pointing to the LiveKit server.
LIVEKIT_URL=ws://localhost:7880
```

### 2. Backend Setup (`/backend`)

The backend is a Python bot that handles the translation pipeline.

```bash
# Navigate to the backend directory
cd backend

# It is recommended to use a virtual environment
python3 -m venv venv
source venv/bin/activate

# Install Python dependencies
pip install livekit vosk sounddevice numpy
```

Before running the bot, you may need to configure the audio devices in `backend/bot.py`. Update the `PHYSICAL_MIC` and `VBCABLE_OUTPUT` variables to match the names of your microphone and virtual audio device as they appear in your system's sound settings.

```python
# backend/bot.py

# ...
# CoreAudio devices
PHYSICAL_MIC = "MacBook Air Microphone" # Or your microphone's name
VBCABLE_OUTPUT = "VB-Cable"
# ...
```

### 3. Model Setup

The backend requires language models from Vosk to perform speech recognition. These are not included in the repository and must be downloaded manually.

1.  Create the directory for the models:
    ```bash
    mkdir -p backend/vosk_models
    ```

2.  Download the following models:
    - **English (India)**: [vosk-model-small-en-in-0.4.zip](https://alphacephei.com/vosk/models/vosk-model-small-en-in-0.4.zip)
    - **Hindi**: [vosk-model-small-hi-0.22.zip](https://alphacephei.com/vosk/models/vosk-model-small-hi-0.22.zip)
    - **Spanish**: [vosk-model-small-es-0.22.zip](https://alphacephei.com/vosk/models/vosk-model-small-es-0.22.zip)
    - **French**: [vosk-model-small-fr-0.22.zip](https://alphacephei.com/vosk/models/vosk-model-small-fr-0.22.zip)

3.  Extract each `.zip` file into the `backend/vosk_models` directory. Your final folder structure should look like this:

    ```
    backend/
    └── vosk_models/
        ├── vosk-model-small-en-in-0.4/
        │   └── ...
        ├── vosk-model-small-hi-0.22/
        │   └── ...
        ├── vosk-model-small-es-0.22/
        │   └── ...
        └── vosk-model-small-fr-0.22/
            └── ...
    ```

## Running the Application

1.  **Start the Frontend**:
    Open a terminal, navigate to the `meet` directory, and run:
    ```bash
    cd meet
    pnpm dev
    ```
    The application will be available at **http://localhost:3000**.

2.  **Start the Backend Bot**:
    Open a second terminal, navigate to the `backend` directory, and run:
    ```bash
    cd backend
    source venv/bin/activate # Activate the virtual environment
    python bot.py
    ```
    The bot will connect to the LiveKit server and wait for participants to join the room `knect-translation-room`.

3.  **Join the Meeting**:
    - Open your browser to **http://localhost:3000**.
    - Enter a room name (e.g., `knect-translation-room`).
    - In the pre-join lobby, select your **Input Language**, **Output Language**, and **Voice Gender**.
    - Join the meeting. The bot will detect your settings and begin translating your speech in real-time.

## How It Works

1.  A user joins a meeting via the Next.js frontend, specifying their language preferences in the UI. This metadata is passed to LiveKit.
2.  The Python bot, connected to the same LiveKit room, receives this metadata.
3.  The bot captures audio from a designated physical microphone.
4.  The audio is transcribed into text using the appropriate Vosk model based on the user's `inputLang`.
5.  The transcribed text is translated to the `outputLang` using a translation service.
6.  The translated text is synthesized into speech using the macOS `say` command, with a voice matching the selected `gender`.
7.  This synthesized audio is played into a virtual audio device (VB-CABLE).
8.  The user's browser is configured to use the VB-CABLE output as its microphone source, broadcasting the translated audio back into the LiveKit room for other participants to hear.
