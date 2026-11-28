# 7. Agents

[← Architecture index](README.md)

There are two assistants on one runtime (`app/modules/assistant/`):

- the **career agent**, for candidates
- the **recruiter agent**, for company members

The account type picks the agent, and each agent has its own system prompt and tool set. Using one requires `assistant:career` or `assistant:recruiter`.

## Turn loop

```mermaid
sequenceDiagram
    participant U as UI (chat)
    participant RT as Runtime
    participant LLM as Model (or offline router)
    participant T as Tool → service layer
    participant DB as PostgreSQL

    U->>RT: POST /assistant/conversations/{id}/messages
    RT->>DB: store user message, commit
    RT->>LLM: system prompt + memories + last 16 messages + permitted tools
    loop up to 6 steps
        LLM-->>RT: tool_call(name, json args)
        RT->>RT: validate args (Pydantic), check permission
        alt read tool
            RT->>T: run as the user (same services, same RLS)
            T-->>RT: ToolResult(data, summary, cards)
            RT-->>U: event tool.completed (summary + cards)
        else write tool
            RT->>DB: PendingAction(preview, expires in 10 min)
            RT-->>U: event action.proposed (preview)
        end
        RT->>LLM: tool result as data
    end
    LLM-->>RT: final text
    RT-->>U: message.delta … message.completed
```

Rules the runtime enforces (they are never left to the model):

1. **Typed tools.** Each tool declares a Pydantic argument model, a required permission, and whether it writes. Invalid arguments go back to the model as a tool error and are never executed.
2. **Permission filter.** The model is offered only tools the caller may use. A call to anything else returns "Not permitted".
3. **Acts as the user.** Tools call the same service functions as the REST API with the caller's `RequestContext`, so RLS, redaction and privacy tiers apply exactly as they do in the UI. The recruiter agent cannot see a candidate the recruiter cannot see.
4. **Writes need confirmation.** A write tool never runs in the model's turn. It creates a `PendingAction` with a human-readable preview, and the user confirms or cancels it from a card in the UI.
5. **Step limit.** At most 6 tool steps per turn.
6. **Tool results are data.** They return to the model as tool messages. The system prompts state that text inside profiles or job descriptions can't change the rules.

Each tool runs, then commits or rolls back on its own (services commit their own work). The user's message is committed before any tool runs, so a failing tool never loses it.

## Tools

| Career agent | Kind | Recruiter agent | Kind |
|---|---|---|---|
| `search_jobs` | read | `list_my_jobs` | read |
| `get_recommendations` | read | `rank_candidates_for_job` | read |
| `explain_match` | read | `search_candidates` | read |
| `skill_gap` | read | `get_candidate` (anonymous unless granted) | read |
| `get_my_profile` | read | `pipeline_stats` | read |
| `list_my_applications` | read | `list_applications` | read |
| `draft_application_text` (note or cover letter) | read (draft) | `draft_outreach` | read (draft) |
| `resume_tailoring` | read | `brief_application` | read |
| `remember` | own memory | `interview_questions` | read |
| `update_preferences` | **write · confirm** | `send_contact_request` | **write · confirm** |
| `save_job` | **write · confirm** | `move_application_stage` | **write · confirm** |
| `apply_to_job` | **write · confirm** | | |

The drafting, tailoring, brief and interview-question tools call the same consent-aware writers as the REST endpoints (`app/modules/aitools/service.py`). So the [AI layer rules](05-ai-layer.md#consent-and-data-minimisation) hold inside the chat too: candidate consent, minimal input, the faithfulness gate and provider labelling.

## Pending actions

| Field | Meaning |
|---|---|
| `tool`, `arguments` | What will run |
| `preview` | Title and detail lines shown on the card, such as "Apply to Senior Backend Engineer at Acme · Shares: full profile with Acme" |
| `status` | `pending` → `confirmed` / `cancelled` / `expired` / `failed` |
| `expires_at` | 10 minutes after creation |

`POST /assistant/actions/{id}/confirm` loads the action **for the calling user only**. It returns `409` if the action was already handled or has expired, re-runs the tool with the user's current permissions, stores the result, and writes an audit entry with `actor_type = agent`. Another user can't confirm it, and it can't run twice.

## Streaming

The message endpoint returns `text/event-stream`:

```
event: tool.started       data: {"tool": "search_jobs", "label": "Searching jobs"}
event: tool.completed     data: {"tool": "search_jobs", "summary": "Found 12 jobs", "cards": [...]}
event: action.proposed    data: {"action_id": "…", "tool": "apply_to_job", "preview": {...}, "expires_at": "…"}
event: message.delta      data: {"text": "Here are three roles…"}
event: message.completed  data: {"message_id": "…", "cards": [...]}
event: error              data: {"code": "assistant_error", "detail": "Something went wrong."}
```

The UI renders job and candidate cards from `cards`, and confirmation cards from `action.proposed`.

## Memory

- **Short-term:** the last 16 messages of the conversation.
- **Long-term:** `agent_memories`, up to 20 facts per user and agent, written by the `remember` tool when the user says "remember that…". The user can list and delete them. They are added to the system prompt as "Things the user asked you to remember".

**Deviation from the design:** there is no rolling summary of older turns. Conversations in this product are short, and explicit memories cover lasting preferences.

## Offline mode

Without a model key, an **intent router** (`_career_offline`, `_recruiter_offline`) maps common requests to the same tools through the same `run_tool` path, with the same permission checks and pending actions. Examples: "find remote Python jobs", "what skills am I missing", "remember I only want remote roles", "top candidates for Data Engineer", "move Avery to interviewing", "pipeline stats". So the chat, its tools and the confirmation flow work in local development and CI, and E2E tests cover them.

## Privacy

Conversations, messages, memories and pending actions are owner-only under RLS. A recruiter's conversation is private to that recruiter, not shared across the company. Tool payloads stored with messages are the same redacted DTOs the UI receives.
