from code_harness.skills.skills_registry import SKILL_REGISTRY

def load_skill(skill_name: str):
    skill = SKILL_REGISTRY.get(skill_name)
    if not skill:
        return f"Skill with {skill} name doesn't exists"
    return skill["content"]