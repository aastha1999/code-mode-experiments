print(type(api))
print([m for m in dir(type(api)) if not m.startswith('_')])
