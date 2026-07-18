def get_algorithm_exports():
    from protected_algorithm_loader import get_algorithm_exports as protected_exports
    return protected_exports()
