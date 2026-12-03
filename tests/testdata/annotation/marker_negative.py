# Ordinary strings that contain directive-like text. None of them is a comment
# or a standalone directive expression, so discovery must return no markers.
text = "@fire: N"
assignment = """@fire: N"""
formatted = f"""@fire: X"""
