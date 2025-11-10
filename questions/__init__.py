import pkgutil
import importlib

QUESTIONS_TREE = {}

for module_info in pkgutil.iter_modules(__path__):
    module = importlib.import_module(f"{__name__}.{module_info.name}")
    if hasattr(module, "TREE"):
        for key in module.TREE:
            if key in QUESTIONS_TREE:
                raise ValueError(f"Дублирующий ключ вопросов: {key} (в файле {module_info.name})")
        QUESTIONS_TREE.update(module.TREE)

# ---- Дополнительная валидация переходов ----
# проверим, что у yes/no переходов есть узлы

for node_id, data in QUESTIONS_TREE.items():
    for branch_key in ("yes", "no"):
        if branch_key in data:
            target = data[branch_key]
            if target not in QUESTIONS_TREE:
                raise ValueError(f"В узле {node_id} указан переход '{branch_key}' → '{target}', но такого узла нет.")
