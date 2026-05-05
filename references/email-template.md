# Email Template

Subject:

```text
Your API credit coupon for tomorrow's Codex meetup
```

Body:

```text
Hi,

Here is your OpenAI API credit coupon for tomorrow, {event_date}, at the {event_name}:
{coupon_code}

How to redeem it:
1. Log in to or sign up at https://platform.openai.com
2. If this is your first time using the platform, click "Start building" in the top-right corner and complete setup.
3. When asked to name your organization, complete that step. You can skip adding members, generating an API key, and adding a credit card.
4. Visit https://platform.openai.com/settings/organization/billing/promotions
5. Enter the coupon code above.

This code is unique to you, so please do not share it.

sent from codex
you can build great things
```

For resends, add one sentence before the signature:

```text
This code was originally sent to {original_recipient}. Please do not share it further.
```
