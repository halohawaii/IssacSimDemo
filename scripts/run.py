# Run any project script from Isaac Sim Script Editor / Console (UTF-8 safe).
#
#   exec(open(r"d:/portfolio/IssacSimDemo/scripts/run.py", encoding="utf-8").read())
#   run("diagnose_particles.py")
#   run("liquid_mix_color.py"); liquid_mix_start("fast")

import os

_ROOT = r"d:/portfolio/IssacSimDemo/scripts"


def run(script_name: str, globals_dict=None) -> None:
    path = os.path.join(_ROOT, script_name)
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    g = globals_dict if globals_dict is not None else globals()
    with open(path, encoding="utf-8") as f:
        exec(f.read(), g)
