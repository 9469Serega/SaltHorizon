import sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
from collections import Counter
import re
acts = C.actor_sub.get_all_level_actors()
C.log("MM", "terrain", C.terrain_actor() and C.terrain_actor().get_actor_scale3d())
C.log("MM", Counter(re.sub(r"[_ ]?\d+$", "", a.get_actor_label()) for a in acts).most_common(40))
for a in acts:
    if a.get_class().get_name() in ("CameraActor", "PlayerStart", "CineCameraActor"):
        C.log("MM", "cam", a.get_actor_label(), a.get_actor_location(), a.get_actor_rotation())
C.quit_soon()
