import sys
from PIL import Image, ImageDraw, ImageFont
B="/tmp/claude-0/pv_before/%s_views.png"; A="/tmp/claude-0/pv_after/%s_views.png"
def font(sz):
    for f in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf","/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"]:
        try: return ImageFont.truetype(f, sz)
        except: pass
    return ImageFont.load_default()
def sheet(names, out, title):
    W=1152; h=384; sc=0.5
    rows=[]
    F=font(22); FT=font(30)
    canvas=Image.new("RGB",(W, 60+len(names)*(int(h*sc)+34)),(28,32,38))
    d=ImageDraw.Draw(canvas)
    d.text((16,14),title,fill=(240,240,240),font=FT)
    y=60
    for n in names:
        try:
            b=Image.open(B%n).convert("RGB"); a=Image.open(A%n).convert("RGB")
        except Exception as e:
            print("skip",n,e); continue
        b=b.resize((int(b.width*sc),int(b.height*sc))); a=a.resize((int(a.width*sc),int(a.height*sc)))
        d.text((16,y+4),n+":  было  →  стало",fill=(255,210,120),font=F)
        canvas.paste(b,(0,y+30)); canvas.paste(a,(W//2,y+30))
        y+=int(h*sc)+34
    canvas=canvas.crop((0,0,W,y))
    canvas.save(out); print(out)
sheet(["player","boar","goat","snake","crab","seagull"], "/mnt/project-files/salt_horizon/screens/v14/models_animals.png","Животные и персонаж: было (слева) → стало (справа)")
sheet(["turtle","hammerhead","ray","barracuda","eel","fish"], "/mnt/project-files/salt_horizon/screens/v14/models_sea.png","Морские существа: было → стало")
sheet(["wall","wall_window","roof","sail","hull_bow","helm","stone_wall"], "/mnt/project-files/salt_horizon/screens/v14/models_building.png","Постройки и лодки: было → стало")
sheet(["campfire","smelter","bed","chest","barrel","lantern","purifier"], "/mnt/project-files/salt_horizon/screens/v14/models_stations.png","Станции и предметы: было → стало")
sheet(["mangrove0","coral_branch0","coral_brain","kelp","driftlog","obsidian_rock","starfish"], "/mnt/project-files/salt_horizon/screens/v14/models_nature.png","Природа: было → стало")
