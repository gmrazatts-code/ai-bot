# Telegram AI Bot — Render Deployment

## 1. Security first
The credentials previously pasted into chat should be treated as exposed. Revoke/rotate:
- Telegram bot token via **@BotFather** (`/revoke`, then obtain a new token).
- OpenAI API key in the OpenAI platform.
- Gemini and News API keys if still active.
- MongoDB database password/credentials; update the MongoDB user password and review access.

Do not paste secrets into source code, GitHub, screenshots, or this README. Add them only in Render's Environment settings.

## 2. Files
- `main.py` — Telegram bot + OpenAI client + Flask health endpoint.
- `requirements.txt` — Python dependencies.
- `render.yaml` — Render Blueprint configuration.

## 3. Required Render environment variables
| Key | Value |
|---|---|
| `BOT_TOKEN` | Your newly rotated Telegram bot token |
| `OPENAI_API_KEY` | Your newly created OpenAI API key |
| `OPENAI_MODEL` | `gpt-4o-mini` (default) |
| `OWNER_ID` | Your Telegram numeric user ID (optional; currently reserved for future owner-only features) |

The app also accepts `OPEN_AI_KEY` as an alias for `OPENAI_API_KEY`, but use the standard name above for new deployments.

`API_ID`, `API_HASH`, `GEMINI_API_KEY`, `GROQ_MODEL`, `MONGO_URI`, and `NEWS_API_KEY` are not used by this version. Do not add them unless you later add features that require them. `OWNER_USERNAME` is not needed; numeric Telegram user IDs are more reliable.

## 4. Deploy on Render
1. Create a GitHub repository and upload these three files to its root.
2. Sign in to Render and choose **New + → Blueprint** (or create a Web Service).
3. Connect the GitHub repository. Render reads `render.yaml`.
4. In the service's **Environment** tab, add `BOT_TOKEN` and `OPENAI_API_KEY`. Add `OWNER_ID` if desired.
5. Deploy and wait for the build to finish.
6. Open `https://YOUR-SERVICE.onrender.com/health`. It should return JSON with `"status": "ok"`.
7. Open your Telegram bot and send `/start`, then send a test message.

For a manually created Web Service use:
- Runtime: Python
- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn main:app --bind 0.0.0.0:$PORT --workers 1 --threads 4`
- Health check path: `/health`

## 5. Important notes
- This version uses Telegram long polling. Keep exactly one running Render instance to avoid competing pollers.
- The free Render web service may spin down when idle; first wake-up can be slow. Check Render's current plan details before relying on always-on service.
- Conversation history is in memory and is cleared when the service restarts or redeploys. `/clear` clears the current chat.
- OpenAI API usage may incur charges. Set usage limits/budget alerts in your OpenAI account.
- Do not expose Render environment variables or commit `.env` files.
