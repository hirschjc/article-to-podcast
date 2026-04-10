# article-to-podcast

Convert web articles to spoken audio and deliver them as a private podcast feed accessible on iPhone via CarPlay.

Save an article URL (or paste text), and the pipeline extracts the content, synthesizes a natural-sounding narration using [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) TTS, and publishes it to a private RSS feed hosted on Netlify. Subscribe in any podcast app (Overcast, Pocket Casts, Apple Podcasts) and listen hands-free via CarPlay.

## Features

- **Three trigger surfaces**: CLI, a browser-based Dashboard tab, or a Kiro IDE hook
- **URL extraction**: Fetches and cleans article text via `trafilatura` (strips ads, captions, boilerplate)
- **Paste-text mode**: Works for paywalled articles, PDFs, emails — anything you can copy
- **Per-source voices**: Assign different Kokoro voices to different publications
- **RSS feed**: Valid RSS 2.0 + iTunes namespace — works with any podcast app
- **Netlify hosting**: Files deploy automatically after each run; Mac doesn't need to be on to listen
- **CarPlay ready**: Browse episodes, play, pause, rewind, speed up

## Requirements

- macOS with Apple Silicon (MPS acceleration)
- Python 3.10+ (3.11 recommended)
- [Netlify CLI](https://docs.netlify.com/cli/get-started/): `npm install -g netlify-cli`
- espeak-ng: `brew install espeak-ng`

## Installation

```bash
git clone https://github.com/YOUR_USERNAME/article-to-podcast.git
cd article-to-podcast
python3.11 -m pip install -r requirements.txt
python3.11 setup.py
```

The setup script verifies dependencies and creates `~/.config/article-to-podcast/config.yaml`.

## Configuration

Edit `~/.config/article-to-podcast/config.yaml`:

```yaml
inbox_file: ~/article-to-podcast/inbox.md
output_directory: ~/article-to-podcast/output
tts_voice: af_heart
feed_title: My Article Podcast
feed_description: Articles converted to audio
feed_url: https://your-netlify-site.netlify.app
netlify_site_name: your-netlify-site
max_episodes: 50
voice_map:
  - domain: nytimes.com
    voice: af_bella
  - domain: theatlantic.com
    voice: bf_emma
  - domain: nymag.com
    voice: af_nicole
```

### Kokoro Voice Quality Reference

| Voice | Grade | Best for |
|-------|-------|----------|
| `af_heart` | A | Default — best overall |
| `af_bella` | A- | News, authoritative sources |
| `bf_emma` | B- | Long-form essays, British feel |
| `af_nicole` | B- | Conversational publications |

## Usage

```bash
# Single URL
python3.11 pipeline.py --url "https://www.nytimes.com/..."

# Pasted text
python3.11 pipeline.py --text-file article.txt --title "Article Title"

# Process all pending entries in inbox.md
python3.11 pipeline.py
```

Then deploy:

```bash
netlify deploy --dir ~/article-to-podcast/output --prod
```

## Subscribing in Overcast

Add URL: `https://your-netlify-site.netlify.app/feed.xml`

Works identically in Pocket Casts and Apple Podcasts.

## Project Structure

```
article-to-podcast/
├── pipeline.py          # Main orchestrator + CLI
├── config.py            # Config loading and validation
├── extractor.py         # trafilatura wrapper + cleaning pass
├── synthesizer.py       # Kokoro-82M TTS wrapper
├── voice_resolver.py    # Per-source voice mapping
├── feed_publisher.py    # RSS 2.0 feed management
├── deployer.py          # Netlify CLI wrapper
├── setup.py             # One-time setup verification
├── requirements.txt
└── tests/
```

## License

MIT
