# Quby: Your Intelligent, Autonomic Learning Partner

For years, Anki has been the gold standard for learners who understand the power of active recall and spaced repetition. It's powerful, but it requires constant, manual effort: you must decide what's important, meticulously craft each card, and manage your knowledge hierarchy yourself.

**Quby is the next evolution: a learning partner that automates the entire process.** It does the hard work *for you*, transforming you from a knowledge manager into a pure learner.

While Anki is a powerful tool, **Quby is an intelligent system.**

## How Quby is Different from Anki

#### 1. From Manual Creation to AI Deconstruction

*   **Anki:** You read a paragraph and must manually identify and type out 1-5 atomic flashcards. This is slow and breaks your learning flow.
*   **Quby:** You highlight the same paragraph and press a hotkey. Quby's AI instantly analyzes the text and creates those 1-5 atomic, perfectly formatted flashcards for you. **Your only job is to capture; Quby handles the creation.**

#### 2. From Static Cards to a Dynamic, Growing Knowledge Web

*   **Anki:** Your cards are static. A card about "Concept A" and "Concept B" will always remain two separate, isolated facts. Connecting them requires you to manually create a new, more complex card.
*   **Quby:** Quby understands when you've mastered "Concept A" and "Concept B". **Autonomically**, its AI synthesizes them into a new, higher-level question. This isn't just a combination—it's a true synthesis of knowledge.

#### 3. From Simple Recall to True Understanding

*   **Anki:** Primarily tests "What is X?".
*   **Quby:** As your knowledge grows, it begins to ask "Why is X important?", "How does X compare to Y?", and "Given scenario Z, how would you apply X and Y?".

You are in complete control of this process. In the settings, you can define exactly how Quby synthesizes knowledge at each level. For example:

*   **Level 2 Synthesis Prompt:** *"Create a 'compare and contrast' question based on these two facts."*
*   **Level 3 Synthesis Prompt:** *"Create a challenging case scenario that requires applying knowledge from both of these cards to solve a problem."*

This means Quby doesn't just test if you remember facts; it actively pushes you to form the critical, high-level connections that define true understanding.

---

## The Quby Philosophy: The 3 'A's

1.  **Atomic:** Quby helps you break down large topics into small, atomic, testable facts. This is the foundation of effective learning. Instead of memorizing a whole page, you master one concept at a time.
2.  **Autonomic:** The system works for you. When you've mastered several atomic facts, Quby's AI engine automatically synthesizes them into higher-level, more complex questions. Your knowledge grows and connects organically, without manual effort.
3.  **Adaptive:** With a powerful spaced repetition system at its core, Quby learns how well you know each card. It schedules reviews at the perfect moment—just before you're about to forget—making your study sessions incredibly efficient.

## Key Features

*   **Effortless Capture:** Instantly capture text from anywhere on your screen with a global hotkey (`Ctrl+Alt+S`).
*   **AI-Powered Deconstruction:** Quby's AI analyzes your captured text and automatically generates precise, atomic question-and-answer flashcards.
*   **Intelligent Synthesis:** As you master basic cards, the AI engine intelligently merges them to create more challenging, conceptual questions, building a deep, interconnected web of knowledge.
*   **Spaced Repetition System (SRS):** An adaptive algorithm schedules card reviews based on your performance (`Again`, `Hard`, `Good`, `Easy`), maximizing memory retention with minimal effort.
*   **Offline First:** Capture notes and review cards even without an internet connection. All AI-processing tasks are queued and run automatically the next time you're online.
*   **Headless Mode:** Capture information without any UI interruption. Perfect for when you're in a flow state of research or reading.
*   **Fully Customizable:** Control everything from the AI prompts and synthesis logic to the review schedule and hotkeys via a comprehensive settings panel.
*   **Knowledge Browser:** Search, sort, and manage all your learning items in a powerful, centralized browser.

## How to Use Quby: A Typical Workflow

### Step 1: Capture Knowledge

1.  Highlight any piece of text on your screen (from a PDF, website, document, etc.).
2.  Press the capture hotkey (**`Ctrl+Alt+S`**).
3.  The **Capture Editor** window will appear.

### Step 2: Classify Your Capture

In the Capture Editor, choose a mode based on the type of information:

*   **`Learned` Mode:** This is the most powerful mode. Use it for paragraphs or sentences containing factual information. Quby's AI will deconstruct this text into multiple atomic Q&A cards.
*   **`Words` Mode:** Use this for single words or short phrases. The AI will generate a definition card, perfect for vocabulary building. This mode automatically adds the `vocabulary` tag.
*   **`Questions` Mode:** Use this if you already have a question. The AI will provide a concise answer, creating a single, ready-to-learn card.

Add relevant, comma-separated **Tags** (e.g., `python, programming, decorators`) to organize your knowledge. This is crucial for the AI to find related concepts for synthesis later.

### Step 3: Review and Strengthen

1.  Open the **Dashboard** from the system tray icon.
2.  It will show you how many cards are due for review.
3.  Click **"Start Review Session"**.
4.  For each card, recall the answer, then click "Show Answer".
5.  Rate your recall honesty:
    *   **Again:** You forgot. It will be shown again soon.
    *   **Hard:** You struggled to remember.
    *   **Good:** You remembered it correctly. This is the normal path.
    *   **Easy:** You knew it instantly. It will be scheduled far in the future.

### Step 4: Watch Your Knowledge Grow Autonomically

As you consistently rate cards as "Good" or "Easy", they will "mature". When two mature cards with a shared tag are found, Quby's AI will automatically:

1.  **Synthesize** a new, higher-level card that connects the concepts.
2.  **Schedule** this new card for review after a "cooldown" period (e.g., a few days).
3.  **Archive** the original, simpler cards, as they have been superseded.

Your knowledge base deepens and becomes more interconnected over time, with zero manual effort required from you.

## Advanced Features & Customization

### Headless Mode

For rapid, uninterrupted capturing, enable **Headless Mode** from the tray icon menu. When active, pressing `Ctrl+Alt+S` will instantly save the capture based on your last-used mode and tags, without showing the Capture Editor.

*   **Stale Tags Prompt:** To prevent accidental mis-tagging after a long break, Quby will prompt you to confirm your tags if you perform a headless capture after a configurable period of inactivity (default: 2 hours).

### The Settings Panel

Access the Settings from the Dashboard or tray icon to fine-tune every aspect of Quby:

*   **General:** Change the theme, hotkeys, AI model name, and configure the Stale Tags feature.
*   **Prompts:** **This is the brain of Quby.** Edit the AI prompts used for deconstruction and synthesis. You can create custom synthesis prompts for specific topics and difficulty levels (e.g., a `python_level_3` prompt).
*   **Review:** Control the spaced repetition system. Set the initial review "cooldown" for newly synthesized cards based on their level. Choose your preferred sorting order for review sessions.

---

In short, if Anki is a manual transmission car that gives a skilled driver great control, **Quby is a state-of-the-art electric vehicle with an intelligent autopilot.** You set the destination (what you want to learn), and Quby handles the complex mechanics of getting you there efficiently, building a rich, interconnected map of your knowledge along the way.