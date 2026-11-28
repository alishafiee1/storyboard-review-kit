Feature: Voice and Model Validation and Pre-flight Cost Preview

  @R1
  Scenario: Invalid voice for known model fails before synthesis
    Given a project with model "elevenlabs/eleven-v4-turbo" which has voices ["george", "sarah"]
    And speaker "میمو" has voice "Erinome"
    When speech synthesis is requested for "میمو" on model "elevenlabs/eleven-v4-turbo"
    Then the line fails immediately with "مدل elevenlabs/eleven-v4-turbo صدای «Erinome» رو نداره؛ صدای گوینده رو عوض کن"
    And zero network synthesis calls are executed

  @R1
  Scenario: Empty catalog allows synthesis with warning
    Given a model with no catalog voices configured
    When speech synthesis is requested
    Then synthesis proceeds without blocking
    And a warning "فهرست صداها خالیه؛ اول «رفرش لیست صداها» رو بزن" is appended to job warnings

  @R1
  Scenario: Project exposes voice problems
    Given dialogue lines belonging to speaker "میمو" whose voice "Erinome" is not supported by the default model
    When the client requests /api/project
    Then the response contains voice_problems detailing the speaker, voice, model, line count and message

  @R2
  Scenario: Speakers panel and voice dialog display red warnings
    Given a project with voice problems
    When the user opens the speakers drawer
    Then a red warning row is displayed for each voice problem
    And when the user opens the voice dialog for a problematic line
    Then a warning message is visible above the "ساخت صدا" button

  @R3
  Scenario: Speaker voice selector offers catalog voices and custom fallback
    Given the default model has catalog voices
    When the user inspects the speaker's voice in the drawer
    Then a select element displays the model's voices
    And selecting "دیگر…" displays a free-text input for custom voice entry

  @R4
  Scenario: Pre-flight estimate endpoint calculates lines, characters and cost
    Given 5 stale dialogue lines totaling 300 characters for a model costing $0.015 per 1k characters
    When the client calls /api/tts/estimate
    Then the response returns lines: 5, chars: 300, and cost_usd approximately 0.0045

  @R4
  Scenario: Confirm dialog prevents request upon cancellation
    Given stale lines exist in the scene
    When the user clicks "ساخت صدای این صحنه"
    Then a confirm dialog appears with lines, character count and price
    When the user clicks "انصراف"
    Then no /api/regen request is transmitted to the server

  @R5
  Scenario: Common Persian synonyms resolve to appropriate tags
    When tone_tags is evaluated for "شوکه"
    Then it resolves to tag "[surprised]" and is marked known
    When tone_tags is evaluated for "خسته" or "همدل"
    Then it resolves to no tags and is marked known
    When tone_tags is evaluated for "گیج"
    Then it resolves to tag "[confused]" and is marked known
    When tone_tags is evaluated for "طعنه"
    Then it resolves to tag "[sarcastic]" and is marked known
    When tone_tags is evaluated for "با صدای کمی بلندتر"
    Then it resolves to tag "[loudly]" and is marked known
