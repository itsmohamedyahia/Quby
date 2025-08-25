```mermaid
graph TD
    subgraph "User Interaction (Real-Time)"
        A[User highlights text] --> B{Presses Ctrl+Alt+S};
        B --> C[Capture GUI Appears];
        C --> D{User selects mode};
        D -- "Questions" mode --> E[Format question string];
        E --> F[Append to questions_for_ai.txt];
        D -- "Learned" mode --> G[Save text to 'knowledge_snippets' table in DB];
    end

    subgraph "Backend Processing (Automated)"
        H{Automation Triggered};
        H -- "End of day" or "10 questions in queue" --> I[Processor wakes up];
        I --> J[Read all questions from questions_for_ai.txt];
        J --> K{Loop through questions};
        K --> L[Send question to Gemini API];
        L --> M[Receive answer];
        M --> N[Save Q&A pair to 'qa_pairs' table in DB];
        N --> K;
        K -- End of Loop --> O[Clear questions_for_ai.txt];
    end

    subgraph "Viewing & Management"
        P[User opens Main App Window / Viewer] --> Q[Read from SQLite Database];
        Q --> R[Display formatted Q&A pairs and Snippets];
        R --> P;
    end

    F --> I;
```