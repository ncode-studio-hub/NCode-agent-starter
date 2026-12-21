"""The gate every tool call passes through before it runs."""

DESTRUCTIVE = {"delete_item"}


class Gate:
    def __init__(self, allow, approve=None):
        self.allow = set(allow)
        self.approve = approve or (lambda name, args: False)

    def check(self, name, args):
        """Return None to run the tool, or a refusal dict to send back to the model."""
        if name not in self.allow:
            return {"refused": True, "reason": f"{name} is not on the allowlist"}
        if name in DESTRUCTIVE and not self.approve(name, args):
            return {"refused": True, "reason": f"{name} is destructive and nobody approved it"}
        return None
