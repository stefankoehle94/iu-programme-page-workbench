# PLANTS: request files whose YAML root is not a mapping. load_request() must raise ValueError (not AttributeError or a half-built request).
CONTENTS = {"list": "- programme: x\n", "empty": "", "scalar": "just text\n", "number": "42\n"}
