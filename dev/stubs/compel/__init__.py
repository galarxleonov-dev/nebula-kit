class Compel:
    def __init__(self, tokenizer, text_encoder, truncate_long_prompts=True, hidden_states_type="last", **kw):
        self.hidden = hidden_states_type

    def __call__(self, text):
        return ("embeds", text, self.hidden)

    def pad_conditioning_tensors_to_same_length(self, items):
        return items
