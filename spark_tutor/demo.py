"""Offline endpoints with fixed responses for the two sample questions."""


class DemoStudent:
    def call(self, messages, **settings):
        seen_hint = any("先检查单位" in m["content"] or "Convert to the same unit" in m["content"]
                        for m in messages)
        text = r"\boxed{150}" if seen_hint else r"\boxed{105}"
        return [dict(text=text, finish="stop") for _ in range(settings["n"])], "demo-student"


class DemoTeacher:
    def call(self, messages, **settings):
        english = messages[0]["content"].startswith("Tutor this math student in English.")
        text = ("Convert to the same unit before adding. <end_of_conversation>" if english
                else "先检查单位：能不能都换成厘米再加？<end_of_conversation>")
        return [dict(text=text, finish="stop")], "demo-teacher"
