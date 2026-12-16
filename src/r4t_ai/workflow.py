"""Audited application boundary; no mail sending or optimizer execution."""

class GovernedAI:
    def __init__(self, decisions, agents, journal, settings):
        self.decisions = decisions
        self.agents = agents
        self.journal = journal
        self.settings = settings
        if not isinstance(decisions.policy, dict):
            raise TypeError("DecisionService must expose its active versioned policy.")
        self.policy = decisions.policy

    def _finish(self, operation, inputs, result, deployment):
        summary = {
            key: value for key, value in result.items()
            if key in {"requires_human", "approved", "blocked", "confidence"}
            and isinstance(value, (bool, int, float))
        }
        summary.update({
            "automatic_threshold": self.policy["thresholds"]["automatic"],
            "proposal_threshold": self.policy["thresholds"]["human_validates"],
            "risk_threshold": self.policy["thresholds"]["guard_block"],
        })
        decision = result.get("guard", result)
        event_id = self.journal.record(
            operation, inputs, result,
            policy_version=self.policy["policy_version"], deployment=deployment,
            summary=summary, metadata={
                "question_version": self.policy["question_version"],
                "decision_model_version": self.policy["model_version"],
                "prompt_version": result.get("prompt_version"),
                "registry": self.policy["registry"],
                "decision_id": decision.get("decision_id"),
                "route": decision.get("route"),
                "answers": decision.get("answers", {}),
                "risks": decision.get("risks", {}),
                "thresholds": decision.get("thresholds", self.policy["thresholds"]),
                "grounding": [{
                    key: document.get(key) for key in
                    ("id", "document_id", "source_hash", "source_version")
                } for document in result.get("grounding", [])],
            },
        )
        return {**result, "audit_event_id": event_id}

    def classify_claim(self, text):
        return self._finish(
            "claim", {"text": text}, self.decisions.classify_claim(text),
            self.settings.decision_deployment,
        )

    def qualify_incident(self, text, warehouses):
        return self._finish(
            "incident", {"text": text, "warehouses": warehouses},
            self.decisions.qualify_incident(text, warehouses),
            self.settings.decision_deployment,
        )

    def guard_reply(self, draft, evidence):
        return self._finish(
            "reply_guard", {"draft": draft, "evidence": evidence},
            self.decisions.guard_reply(draft, evidence),
            self.settings.decision_deployment,
        )

    def draft_support(self, message, evidence, assistant_id):
        return self._finish(
            "support_draft", {"message": message, "evidence": evidence},
            self.agents.draft_support(
                message, evidence, self.decisions, assistant_id=assistant_id,
            ),
            self.settings.model_deployment,
        )

    def explain_incident(self, incident, optimizer_proposal, assistant_id):
        return self._finish(
            "incident_explanation", {"incident": incident, "proposal": optimizer_proposal},
            self.agents.explain_incident(
                incident, optimizer_proposal, assistant_id=assistant_id,
            ),
            self.settings.model_deployment,
        )
