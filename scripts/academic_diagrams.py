import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch


def diagram(path, rows, title):
    height = 1.75 if len(rows) == 1 else 2.75
    fig, ax = plt.subplots(figsize=(8.6,height), layout="constrained")
    ax.set(xlim=(0,1),ylim=(0,1))
    ax.axis("off")
    ax.text(.02,.94,title,fontsize=12,weight="bold",color="#173341",va="top")
    centers = []
    for j,row in enumerate(rows):
        cy = .40 if len(rows)==1 else .65-j*.40
        step = .96/len(row)
        yy = []
        for i,label in enumerate(row):
            cx = .02 + (i+.5)*step
            width = step*.84
            box = FancyBboxPatch(
                (cx-width/2,cy-.13),width,.26,boxstyle="round,pad=0.005,rounding_size=0.018",
                fc="#EEF3F4" if not j else "#F3F1EA",ec="#184A57",lw=1.0,
            )
            ax.add_patch(box)
            ax.text(cx,cy,label,ha="center",va="center",fontsize=9,color="#143643",linespacing=1.3)
            yy.append((cx,cy,width))
        centers.append(yy)
        for a,b in zip(yy,yy[1:]):
            ax.add_patch(FancyArrowPatch((a[0]+a[2]/2,a[1]),(b[0]-b[2]/2,b[1]),
                                         arrowstyle="-|>",mutation_scale=10,color="#336574",lw=1.0))
    if len(rows)>1:
        a,b=centers[0][-1],centers[1][-2]
        ax.add_patch(FancyArrowPatch((a[0],a[1]-.13),(b[0],b[1]+.13),
                                     arrowstyle="-|>",mutation_scale=10,color="#336574",lw=1.0))
        # The online row uses independent operational inputs. The vertical edge points
        # from the private versioned stores to evidence recovery.
    fig.savefig(path,dpi=165)
    plt.close(fig)


def save(folder):
    diagram(folder/"proceso_referencia.png", [{
        0:"Recepción y\nacondicionamiento",1:"Transformación y\nsegregación",2:"Caracterización y\nconsulta",3:"Ensayo y\ncotización",
    }.values()], "Proceso de referencia sectorial")
    diagram(folder/"flujo_framework.png", [
        ["ZIP e inventarios","Validación y\nextracción","Lingua, spaCy y\nfragmentación","Índices, grafo y\nSQLite"],
        ["Streamlit y\nperfil","Guardas y\nrouter","Recuperación y\nfusión","CRAG, decisión\ny citas"],
    ], "Flujo de datos y consulta")
