"""Integrated five-screen Pygame application for Smart Racing Championship."""
import os
import pygame
from ..core.track_io import load_track
from ..game.setup import build_race, load_track_extra, default_racers
from ..game.championship import Championship
from ..core.models import ChampionshipEntry
from ..core.results import SortStats
from ..core import constants as K
from ..ranking.api import merge_sort, quick_sort, heap_sort, top_k
from ..ranking.live import LiveTopK
from .base import Screen
from .graph_draw import draw_graph, draw_text
from .route_view import Viewport
from .route_planner import RoutePlannerScreen
from .lab_a import PANELS_A
from .lab_b import all_panels
from .racing_overlays import RacingOverlays

BG=(18,22,30); FG=(230,234,242); ACC=(67,155,225); MUTED=(150,160,175)
CAR_COLORS=((70,190,255),(255,100,100),(255,190,70),(130,220,130))

class RankingPanel:
    """Step panel over the exact ranking functions used by the championship dashboard."""
    title="Ranking sorts and top-k"
    def reset(self, graph):
        self.graph=graph
        self.entries=[ChampionshipEntry(i, (i*17)%41, (i*3)%5, (i*7)%18, 20.0+i) for i in range(12)]
        self.algorithms=[merge_sort,quick_sort,heap_sort]
        self.index=0; self.rows=[]; self.stats=SortStats()
    def rewind(self): self.reset(self.graph)
    def step(self):
        if self.index>=4: return
        self.stats=SortStats()
        if self.index<3: self.rows=self.algorithms[self.index](self.entries,stats=self.stats)
        else: self.rows=top_k(self.entries,3,stats=self.stats)
        self.index+=1
    @property
    def finished(self): return self.index>=4
    def counters(self): return {"step":self.index,"comparisons":self.stats.comparisons,"runtime_s":self.stats.runtime_s,"rows":len(self.rows)}
    def draw(self,surface,rect):
        x,y,w,h=rect; surface.fill(BG)
        names=["Merge Sort","Quick Sort","Heap Sort","Top-3 heap retrieval"]
        draw_text(surface,self.title+" - step with SPACE",(x+12,y+12),26,FG)
        draw_text(surface,"Next: "+(names[self.index] if self.index<4 else "complete"),(x+12,y+48),21,ACC)
        for i,e in enumerate(self.rows[:12]):
            draw_text(surface,f"{i+1:>2}. Racer {e.racerId}  points {e.totalPoints}  wins {e.wins}  finish-sum {e.sumOfFinishPositions}",(x+22,y+88+i*31),19,FG)
class RacingApp:
    """Small screen manager that reuses the project gameplay and algorithm APIs."""
    def __init__(self):
        pygame.init()
        self.surface=pygame.display.set_mode((1180,760),pygame.RESIZABLE)
        pygame.display.set_caption("Smart Racing Championship")
        self.clock=pygame.time.Clock(); self.running=True; self.page="menu"
        root=os.path.abspath(os.path.join(os.path.dirname(__file__),"..",".."))
        self.track_paths=[os.path.join(root,"tracks",f"circuit{i}.json") for i in (1,2,3)]
        self.track_index=0; self.preset="Balanced"; self.race_no=0; self.champ=None
        self.graph=load_track(self.track_paths[0]); self.planner=RoutePlannerScreen()
        self.engine=None; self.race_paused=False; self.overlay=RacingOverlays()
        self.panels=[c() for c in PANELS_A]+all_panels()+[RankingPanel()]; self.panel_index=0
        self.sorts=(merge_sort,quick_sort,heap_sort); self.sort_index=0
        self.entries={i:ChampionshipEntry(i) for i in range(4)}
        self.message="Choose a mode. All opponents use deterministic strategies."

    def begin_series(self):
        self.race_no=0; self.champ=Championship(range(4),3); self.track_index=0; self.open_planner()

    def open_planner(self):
        self.graph=load_track(self.track_paths[self.track_index]); self.planner.on_enter(self,graph=self.graph); self.planner.model.set_preset(self.preset); self.page="planner"

    def start_race(self):
        self.preset=self.planner.model.preset
        self.engine, self.graph, self.events=build_race(self.track_paths[self.track_index],preset=self.preset)
        self.race_paused=False; self.page="race"

    def finish_race(self):
        scored=self.champ.record_race(self.engine.results(self.race_no+1)) if self.champ else self.engine.results(1)
        if self.champ:
            self.entries=self.champ.entries
        self.message="Race complete. Press Enter for the next circuit or D for standings."
        self.page="between"

    def enter_lab(self):
        self.graph=load_track(self.track_paths[self.track_index])
        for p in self.panels:
            p.reset(self.graph)
        self.panel_index=0; self.page="lab"

    def run(self):
        while self.running:
            dt=min(self.clock.tick(60)/1000.0,0.05)
            for event in pygame.event.get():
                if event.type==pygame.QUIT: self.running=False
                else: self.handle(event)
            if self.page=="race" and not self.race_paused:
                self.engine.step(dt*12)
                if self.engine.is_finished(): self.finish_race()
            self.draw()
        pygame.quit()

    def handle(self,event):
        if self.page=="planner":
            if event.type==pygame.KEYDOWN and event.key==pygame.K_RETURN: self.start_race(); return
            if self.planner.handle_event(event)=="main_menu": self.page="menu"
            return
        if event.type!=pygame.KEYDOWN: return
        k=event.key
        if self.page=="menu":
            if k in (pygame.K_1,pygame.K_c): self.begin_series()
            elif k in (pygame.K_2,pygame.K_q): self.champ=Championship(range(4),1); self.race_no=0; self.track_index=0; self.open_planner()
            elif k in (pygame.K_3,pygame.K_r): self.open_planner()
            elif k==pygame.K_p:
                presets=list(K.PRESETS)
                self.preset=presets[(presets.index(self.preset)+1)%len(presets)]
                self.message="Route preset: "+self.preset
            elif k in (pygame.K_4,pygame.K_l): self.enter_lab()
            elif k==pygame.K_i: self.page="instructions"
            elif k in (pygame.K_5,pygame.K_d): self.page="dashboard"
            elif k==pygame.K_ESCAPE: self.running=False
        elif self.page=="race":
            if k==pygame.K_SPACE: self.race_paused=not self.race_paused
            elif k==pygame.K_n: self.engine.request_nitro(0)
            elif k==pygame.K_r: self.open_planner()
            elif k==pygame.K_ESCAPE: self.page="menu"
        elif self.page=="between":
            if k==pygame.K_d: self.page="dashboard"
            elif k in (pygame.K_RETURN,pygame.K_SPACE):
                if self.champ and self.champ.is_complete(): self.page="dashboard"
                else:
                    self.track_index+=1; self.race_no+=1; self.open_planner()
        elif self.page=="instructions":
            if k==pygame.K_ESCAPE: self.page="menu"
        elif self.page=="lab":
            if k==pygame.K_ESCAPE: self.page="menu"
            elif k in (pygame.K_RIGHT,pygame.K_SPACE): self.panels[self.panel_index].step()
            elif k==pygame.K_LEFT: self.panels[self.panel_index].rewind()
            elif pygame.K_1<=k<=pygame.K_9:
                self.panel_index=min(k-pygame.K_1,len(self.panels)-1)
                self.panels[self.panel_index].reset(self.graph)
        elif self.page=="dashboard":
            if k==pygame.K_ESCAPE: self.page="menu"
            elif k==pygame.K_TAB: self.sort_index=(self.sort_index+1)%3

    def draw_header(self,title,help_text):
        self.surface.fill(BG); draw_text(self.surface,title,(24,16),34,FG)
        draw_text(self.surface,help_text,(24,54),19,MUTED)

    def draw(self):
        if self.page=="planner":
            self.planner.draw(self.surface)
            draw_text(self.surface,"ENTER start race | A choose BFS/DFS/Dijkstra/A* | Esc menu",(20,12),19,FG)
        elif self.page=="race": self.draw_race()
        elif self.page=="lab": self.draw_lab()
        elif self.page=="dashboard": self.draw_dashboard()
        elif self.page=="instructions": self.draw_instructions()
        elif self.page=="between":
            self.draw_header("Race results",self.message)
            rows=self.engine.results(self.race_no+1)
            for i,r in enumerate(rows):
                racer=next(x for x in self.engine.racers if x.id==r.racerId)
                draw_text(self.surface,f"{r.finishPosition}. {racer.name}   {r.finishTime:.1f}s",(70,150+i*48),26,FG)
            draw_text(self.surface,"ENTER next circuit   D standings",(70,440),22,ACC)
        else: self.draw_menu()
        pygame.display.flip()

    def draw_menu(self):
        self.draw_header("SMART RACING CHAMPIONSHIP","A changing road network. Plan routes, manage fuel and react to events.")
        labels=["1  Start Championship (3 circuits)","2  Quick Race","3  Track Explorer / Route Planner",
                "4  Algorithm Lab / Visualization","5  Championship Dashboard","I  Instructions / race controls","Esc  Quit"]
        draw_text(self.surface,"Current preset: "+self.preset+" (P changes it)",(100,116),21,FG)
        for i,s in enumerate(labels): draw_text(self.surface,s,(100,150+i*66),30,ACC if i<5 else MUTED)
        draw_text(self.surface,"Deterministic opponents | BFS, DFS, Dijkstra, A*, DP, Greedy, MST, Backtracking and ranking",(55,625),20,FG)

    def draw_race(self):
        state=self.engine.state(); w,h=self.surface.get_size(); maprect=(0,80,int(w*.7),h-100)
        vp=Viewport(self.graph,maprect); self.surface.fill(BG); draw_graph(self.surface,self.graph,vp)
        for i,r in enumerate(self.engine.racers):
            x,y=self.engine.car_position(r.id); pygame.draw.circle(self.surface,CAR_COLORS[i%4],vp.to_screen(x,y),8)
        x0=int(w*.71); draw_text(self.surface,"RACE  %s"%self.graph.name,(x0,24),25,FG)
        draw_text(self.surface,"Time %.1fs | lap limit %s"%(state.time, self.engine.laps),(x0,58),20,FG)
        for i,r in enumerate(self.engine.racers):
            y=110+i*74
            draw_text(self.surface,f"{r.name}  lap {r.lap}  CP {r.nextCheckpoint}/10",(x0,y),19,CAR_COLORS[i%4])
            draw_text(self.surface,f"Fuel {r.fuel:.1f}  Nitro {r.nitroCharges}  {r.totalTime:.1f}s",(x0,y+24),17,FG)
        self.overlay.draw(self.surface,state,(x0,430,w-x0-12,220))
        draw_text(self.surface,"SPACE pause | N nitro | R route planner | Esc menu",(20,h-28),18,FG)

    def draw_lab(self):
        names=["BFS","DFS","Dijkstra","A*","Knapsack / Greedy","Refuel DP","Event heap","MST","Backtracking","Ranking sorts / top-k"]
        p=self.panels[self.panel_index]; self.draw_header("Algorithm Lab",f"{self.panel_index+1}/{len(self.panels)} {names[self.panel_index]} | arrows/space step, left replay, 1-9 select, Esc menu")
        p.draw(self.surface,(8,86,self.surface.get_width()-16,self.surface.get_height()-96))
        c=p.counters()
        draw_text(self.surface,"Counters: "+str(c),(16,self.surface.get_height()-26),16,FG)

    def draw_instructions(self):
        self.draw_header("Instructions and Controls","Esc returns to the main menu")
        lines=["Menu: 1 championship, 2 quick race, 3 route planner, 4 algorithm lab, 5 dashboard.","Press P in the menu to cycle Balanced, Speed, Economy and Safety route presets.","Route planner: click vertices to set endpoints; A switches A*/Dijkstra; C changes point/checkpoint mode.","Use X to block/unblock a road; arrow keys compare alternative routes; Enter starts the race.","Race: Space pauses, N requests nitro; route plans update automatically after graph events.","Algorithm lab: number keys select panels, Space/Right advances, Left rewinds; 0 selects ranking sort panel.","Championship: Enter advances through the three circuits; the final dashboard names the champion."]
        for i,line in enumerate(lines): draw_text(self.surface,line,(40,130+i*48),20,FG)

    def draw_dashboard(self):
        fn=self.sorts[self.sort_index]; ranking=fn(list(self.entries.values())); top=LiveTopK(3,list(self.entries.values())).top()
        self.draw_header("Championship Dashboard",f"Ranking: {fn.__name__} | TAB changes sort | top-3 via heap | Esc menu")
        draw_text(self.surface,"POS  RACER     POINTS  WINS  FINISH SUM  FASTEST LAP",(60,115),21,ACC)
        for i,e in enumerate(ranking):
            draw_text(self.surface,f"{i+1:>2}   Racer {e.racerId}      {e.totalPoints:>3}     {e.wins:>2}      {e.sumOfFinishPositions:>3}       {e.bestFastestLap:.2f}",(60,158+i*42),21,FG)
        draw_text(self.surface,"Live top 3: "+", ".join(str(e.racerId) for e in top),(60,370),23,ACC)
        if self.champ and self.champ.is_complete(): draw_text(self.surface,"Champion: racer %d"%self.champ.champion().racerId,(60,430),29,FG)

    def run_app(self): self.run()

def run_app(): RacingApp().run()
