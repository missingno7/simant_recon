"""Directed semantic inputs. The adapters give these values DOS representations."""
from dataclasses import dataclass, field
from typing import Callable

import model
import animations


@dataclass
class Case:
    effect: str
    label: str
    entry: str
    operation: Callable
    state: dict
    args: tuple = ()
    s: int = 0x1234
    r: int = 0x94A113FA
    mac: int = 100
    soft: int = 40
    services: str = ""
    setup: dict = field(default_factory=dict)
    model_args: tuple | None = None
    external: dict = field(default_factory=dict)
    return_kind: str = "void"


def animals():
    cat = dict(CatOn=1, CatX=260, CatY=25, CatFrame=1, CatDir=2, CatCycle=101, CatDelay=100,
               DogX=470, DogY=100, DogDir=2, BoyHere=0, GlobalKey=0, MapMode=0, YardMode=0)
    for label, overrides, seed, mac in (
        ("yard-meow-skips-sit", {}, 16, 100),
        ("house-meow-skips-sit", {"YardMode": 1}, 16, 100),
        ("strategy-sits", {"YardMode": 2}, 16, 100),
        ("graphic-bars-sit", {"YardMode": 3}, 16, 100),
        ("patch-sits", {"MapMode": 1}, 16, 100),
        ("nest-sits", {"MapMode": 2}, 16, 100),
        ("scent-sits", {"MapMode": 8}, 16, 100),
        ("closed-logical-yard-chase", {"DogX": 270, "DogY": 25, "BoyHere": 1}, 21, 100),
        ("nest-chase-silent", {"DogX": 270, "DogY": 25, "BoyHere": 1, "MapMode": 3}, 21, 100),
        ("upper-edge-turn", {"CatX": 495}, 21, 100),
        ("sit-wrap", {"CatOn": 2, "CatCycle": 29, "CatFrame": 12}, 16, 100),
    ):
        yield Case("cat-view-branch", label, "SimCat", model.cat, cat | overrides, s=seed, mac=mac)
    for label, overrides, seed, mac in (
        ("deadline-equality", {"CatOn": 0}, 16, 100),
        ("spawn-in-strategic-map", {"CatOn": 0, "MapMode": 3}, 16, 101),
        ("spawn-rejected", {"CatOn": 0}, 21, 101),
        ("debug-spawn-after-draw", {"CatOn": 0, "GlobalKey": 0x8D}, 21, 101),
        ("chase-cooldown", {"CatOn": 3, "CatFrame": 29}, 21, 101),
    ):
        yield Case("cat-clock", label, "SimCat", model.cat, cat | overrides, s=seed, mac=mac)

    bird = dict(BirdOn=0, BirdX=70, BirdY=70, BirdFrame=0, BirdGoalX=80, BirdGoalY=70,
                BirdDelay=40, main_iteration_count=41, CurYardPnt=[5, 2],
                SwarmCntB=9, SwarmCntR=3, QueenStorageB=13, QueenStorageR=0, MapMode=0, YardMode=0)
    for label, overrides in (
        ("flight", {}),
        ("zero-stock-still-draws", {"SwarmCntB": 0, "SwarmCntR": 0}),
        ("left-patch-no-draw", {"CurYardPnt": [4, 2]}),
        ("deadline-equality", {"main_iteration_count": 40}),
        ("departure-exits", {"BirdOn": 2, "BirdY": 4}),
        ("feed-open", {"BirdOn": 1}),
        ("feed-house", {"BirdOn": 1, "YardMode": 1}),
        ("feed-bars-silent", {"BirdOn": 1, "YardMode": 3}),
    ):
        effect = "bird-and-dog-audio" if label.startswith("feed") else "bird-clock"
        yield Case(effect, label, "SimBird", model.bird, bird | overrides)
    for label, map_mode, mode, kind, now in (
        ("bark-kind-0", 0, 0, 0, 101), ("bark-kind-1", 0, 1, 1, 101),
        ("bark-kind-2", 0, 0, 2, 101), ("bark-kind-3", 0, 0, 3, 101),
        ("bark-unknown-kind-cooldown", 0, 0, 4, 101), ("bark-equality", 0, 0, 1, 100),
        ("bark-closed", 1, 0, 1, 101), ("bark-strategic", 0, 2, 1, 101),
    ):
        yield Case("bird-and-dog-audio", label, "MakeBark", model.bark,
                   dict(MapMode=map_mode, YardMode=mode, DogBarkDelay=100), (kind, 5), mac=now)
    bark_state = dict(MapMode=0, YardMode=0, DogBarkDelay=100, DogPx=6, DogPy=6,
                      BoyPx=6, BoyPy=6, BoyIsMowing=1, YardCycle=3)
    for label, changes in (
        ("mower-overlap", {}), ("mower-adjacent", {"BoyPx": 5}),
        ("mower-overlap-silent-on-map", {"MapMode": 1}),
        ("follow-across-patches", {"BoyPx": 8, "BoyPy": 8}),
    ):
        yield Case("bird-and-dog-audio", label, "FollowBoyDir", model.follow_boy, bark_state | changes,
                   mac=101, return_kind="s16")
    dog = dict(DogDir=4, DogTurnCnt=3, DogFrame=0, DogX=252, DogY=105,
               DogPx=5, DogPy=5, YardCycle=3, DogBarkDelay=100, MapMode=0, YardMode=0)
    for label, changes, seed in (
        ("dog-frame-and-kind-before-bark", {}, 3),
        ("dog-frame-roll-when-hidden", {"MapMode": 1}, 3),
        ("dog-frame-rejected-coin", {}, 1),
        ("dog-movement-frame", {"DogDir": 2}, 3),
        ("dog-enters-bark-frame", {"DogDir": 1}, 5),
    ):
        yield Case("bird-and-dog-audio", label, "SimDog", model.dog_frame, dog | changes, s=seed, mac=101)


def yard():
    yield Case("yard-rain", "full-width", "DrawRain", model.rain, {}, services="yard")
    yield Case("yard-rain", "half-width", "DrawRain", model.rain, {}, services="yard",
               setup={"gfx_screen_width_pixels": 320})
    swarm = dict(MapMode=0, CurYardPnt=[11, 8], SwarmCentX=0, SwarmCentY=0,
                 SwarmCntB=19, QueenStorageB=18, SwarmCntR=4, QueenStorageR=2,
                 SwarmXB=[-16, 15, 16, -15] + [4] * 12,
                 SwarmYB=[15, -15, 0, 0] + [4] * 12,
                 SwarmXR=[-16, 15, -16, 16] + [0] * 12,
                 SwarmYR=[0, 15, 20, -15] + [0] * 12)
    for mode in (0, 1):
        yield Case("yard-swarms", f"map-{mode}", "DrawSwarm", model.swarms, swarm | {"MapMode": mode},
                   services="yard")
    msg = dict(BoyMsgCnt=100, BoyMessOn=1, BoyMsgOffset=2)
    for limit in (22, 23):
        yield Case("yard-human-message", f"message-{limit}", "SendBoyMsg", model.send_boy, msg, (limit,))
    for frame, paused, now in ((0, 0, 100), (0, 0, 101), (200, 0, 101), (0, 1, 101)):
        yield Case("yard-human-message", f"frame-{frame}-{paused}-{now}", "DrawSimKid", model.boy_expiry,
                   msg | dict(GamePaused=paused, BoyFrame=frame), mac=now, services="yard")
    for here, paused in ((3, 0), (3, 1), (4, 0), (2, 0)):
        yield Case("human-text-and-audio", f"mower-{here}-{paused}", "DrawMower", model.mower,
                   dict(BoyHere=here, BoyFrame=0, GamePaused=paused), services="yard")
    for label, mode, overrides in (
        ("graphical-yard-order", 0, {}),
        ("graphical-house-paused", 1, {"GamePaused": 1, "BoyHere": 0}),
        ("boy-absent-and-no-rain", 0, {"BoyHere": 0, "RainOn": 0}),
        ("boy-frame-negative", 0, {"BoyFrame": -1}),
        ("strategic", 2, {}),
        ("bars", 3, {}),
    ):
        inputs = swarm | msg | dict(CatOn=0, BirdOn=0, BoyHere=3, BoyFrame=0, GamePaused=0,
                                    RainOn=1, ForSaleState=0, ColonyUpdateFlag=1, SwarmCntB=2)
        yield Case("ribbons-and-colony-redraw", label, "Draw_SimYard", model.yard_update,
                   inputs | overrides, (mode, 0), mac=101, services="yard")
    for is_open in (False, True):
        state = swarm | msg | dict(CatOn=0, BirdOn=0, BoyHere=0, BoyFrame=0, GamePaused=1, RainOn=1,
                                   ForSaleState=0, ColonyUpdateFlag=1, SwarmCntB=2, YardMode=0,
                                   newMapForce=1, map_yard_redraw_pending=1, mapMessage=1, map_message_deadline=39)
        yield Case("ribbons-and-colony-redraw", f"window-admission-{is_open}", "DrawYard", model.yard_redraw,
                   state, services="yard", external={"yard_open": is_open})


def balloons():
    queue = dict(message_balloon_count=0, CurBalloonPnts=[0] * 12, CurBalloonPlane=[0] * 6,
                 CurBalloonFlags=[0] * 6, CurBalloonMsgs=[0] * 6, MapPlane=1, MapPnt=[0, 0],
                 tileWidth=16, tileHeight=16, edit_view_columns_tiles=20, edit_view_rows_tiles=12)
    ant = queue | dict(SillySoundsOptionStorage=1, ELayerMode=-1, GamePaused=0)
    for channel in ("Fight", "Egg", "Queen", "Rest"):
        ant.update({channel + "BalloonCnt": 0, "Last" + channel + "Pnt": [5, 5],
                    "Last" + channel + "Plane": 1, "Cur" + channel + "Pnt": [-1, -1],
                    "Cur" + channel + "Plane": 3})
    for i, speaker in enumerate(("BFight", "RFight", "Egg", "Queen", "Rest")):
        index = "egg_message_index" if speaker == "Egg" else speaker + "BalloonIndex"
        ant.update({speaker + "Msgs": [i * 3 + 1, i * 3 + 2, 0], "Want" + speaker + "Balloon": 1,
                    speaker + "BalloonTicks": 35, index: 1})
    for label, overrides, seed in (
        ("adopt-five-channels", {}, 0x1234),
        ("adopt-and-wrap-all", {}, 1),
        ("adopt-with-queue-full", {"message_balloon_count": 6}, 1),
        ("adopt-paused-fights-retain-wants", {"GamePaused": 1}, 1),
        ("scent-rejects", {"ELayerMode": 1}, 1), ("silly-off", {"SillySoundsOptionStorage": 0}, 1),
        ("expiry-equality", {**{c + "BalloonCnt": 1 for c in ("Fight", "Egg", "Queen", "Rest")},
                             **{c + "BalloonTicks": 40 for c in ("BFight", "RFight", "Egg", "Queen", "Rest")}}, 1),
    ):
        yield Case("ant-speech", label, "PreDrawBalloons", model.ant_speech, ant | overrides, s=seed)
    for channel in ("Fight", "Egg", "Queen", "Rest"):
        for label, point in (("retain", [5, 5]), ("replace", [2, 3]), ("hidden", [2, 2])):
            yield Case("ant-speech", f"{channel}-{label}", channel + "Balloons", model.report,
                       ant | {"Cur" + channel + "Pnt": [5, 5], "Cur" + channel + "Plane": 1},
                       (*point, 1), model_args=(*point, 1, channel))

    for label, msg, planes in (
        ("skip-invisible", [1, 2, 3], [3, 1, 1]),
        ("stop-on-null", [1, 0, 3], [3, 1, 1]),
        ("first-of-two", [1, 2, 3], [1, 1, 1]),
    ):
        inputs = queue | dict(message_balloon_count=3, CurBalloonMsgs=msg + [0] * 3,
                              CurBalloonPlane=planes + [0] * 3, CurBalloonPnts=[72, 88] * 6)
        yield Case("balloon-composite", label, "DrawBalloons", model.composite, inputs, services="composite")
    # Complete queue exits and each supported renderer/clip branch. These are
    # completed-call contracts; stale queues with later visible rows after index2
    # have a separate frame-alias frontier in render_closure.py.
    for mode in (1, 2, 3):
        for index in range(6):
            inputs = queue | dict(message_balloon_count=index + 1,
                CurBalloonMsgs=list(range(1, index + 2)) + [0] * (5-index),
                CurBalloonPlane=[3]*index + [1]*(6-index), CurBalloonPnts=[72,88]*6)
            yield Case("balloon-composite", f"renderer-{mode}-visible-{index}", "DrawBalloons",
                       model.composite, inputs, services="composite",
                       setup={"edit_tile_renderer_kind":mode,
                              "spider_redraw_tile_left":500 if index&1 else 0})
    for index in range(6):
        inputs=queue | dict(message_balloon_count=6,
            CurBalloonMsgs=list(range(1,index+1)) + [0] + list(range(index+2,7)),
            CurBalloonPlane=[3]*index+[1]*(6-index),CurBalloonPnts=[72,88]*6)
        yield Case("balloon-composite", f"null-at-{index}", "DrawBalloons",model.composite,inputs,services="composite")
    yield Case("balloon-composite", "empty-queue", "DrawBalloons",model.composite,queue,services="composite")
    yield Case("balloon-composite", "all-off-plane", "DrawBalloons",model.composite,
               queue | dict(message_balloon_count=6,CurBalloonMsgs=list(range(1,7)),
                            CurBalloonPlane=[3]*6,CurBalloonPnts=[72,88]*6),services="composite")
    yield Case("balloon-composite", "first-of-six", "DrawBalloons",model.composite,
               queue | dict(message_balloon_count=6,CurBalloonMsgs=list(range(1,7)),
                            CurBalloonPlane=[1]*6,CurBalloonPnts=[72,88]*6),services="composite")
    for label, s_mode, me_mode, seed in (
        ("static", 1, 5, 1), ("wild", 2, 5, 1), ("controlled", 1, 6, 0x8000),
        ("variant-three", 2, 0, 0x8001), ("variant-zero-from-roll", 2, 0, 2),
    ):
        yield Case("spider-palps", label, "DrawPalps", model.palps, dict(SMode=s_mode, MeSMode=me_mode),
                   (48, 48, 0), services="palps", s=seed)
    spider_view = dict(MapPlane=1, MapPnt=[2, 2], SpidOn=1, SpidX=160, SpidY=160, gfx_display_mode=0,
                       tileWidth=16, tileHeight=16, edit_view_columns_tiles=8, edit_view_rows_tiles=8,
                       spider_composite_rect=[0, 0, 0, 0], spider_composite_bitmap=[0, 0],
                       spider_redraw_tile_left=0, spider_redraw_tile_top=0)
    for label, changes in (
        ("anchor-upper-inclusive", {}), ("past-right-edge", {"SpidX": 161}),
        ("past-lower-edge", {"SpidY": 161}), ("anchor-origin", {"SpidX": 32, "SpidY": 32}),
        ("nest-view", {"MapPlane": 2}), ("spider-absent", {"SpidOn": 0}),
        ("scaled-anchor", {"gfx_display_mode": 2, "tileWidth": 12, "tileHeight": 12, "SpidX": 161}),
    ):
        yield Case("spider-palps", label, "PreDrawSpider", model.admit_spider, spider_view | changes)
    spider = queue | dict(SillySoundsOptionStorage=1, SMode=2, MeSMode=0, LastSMode=2, SpidDir=2,
                          SpidX=128, SpidY=128, GamePaused=0, SpidBalloonTicks=39,
                          WantSpiderBalloon=0, spider_message_variant=4, SpiderMsgs=list(range(1, 26)))
    for label, overrides in (
        ("speech-wrap", {}), ("expiry-equality", {"SpidBalloonTicks": 40}),
        ("reset-after-rolls", {"LastSMode": 1}), ("reset-even-paused", {"GamePaused": 1, "LastSMode": 1}),
        ("death-frame", {"SMode": 5}), ("silly-off-still-palps", {"SillySoundsOptionStorage": 0}),
    ):
        yield Case("spider-speech", label, "DrawSpider", model.spider, spider | overrides,
                   services="spider", s=1)


def misc():
    for value, duration, mode, options in (
        (1, 5, 0, 1), (2, -2, 1, 0), (2, 8, 0, 0), (0, -2, 0, 0),
    ):
        inputs = dict(OptionStates=[0, 0, 0, 0, options], editMessage=0, mapMessage=0,
                      edit_message_deadline=0x7FFFFFFF, map_message_deadline=0x7FFFFFFF,
                      edit_message_dirty=0, map_yard_redraw_pending=0)
        yield Case("ribbons-and-colony-redraw", f"post-ribbon-{value}-{duration}", "EditMessage",
                   model.ribbon_message, inputs, (value, 0, duration & 65535, (duration >> 16) & 65535, mode),
                   model_args=(value, duration, mode))
    for now in (40, 41):
        yield Case("ribbons-and-colony-redraw", f"expire-yard-{now}", "yard_update_message", model.yard_ribbon,
                   dict(mapMessage=1, map_message_deadline=40, map_yard_redraw_pending=0, YardMode=2), soft=now)
        yield Case("ribbons-and-colony-redraw", f"expire-edit-{now}", "edit_render_viewport", model.edit_ribbon,
                   dict(editMessage=1, edit_message_deadline=40, edit_message_dirty=1),
                   soft=now, services="edit-ribbon")
    for mode, now in ((1, 40), (1, 41), (0, 41)):
        yield Case("ribbons-and-colony-redraw", f"expire-map-{mode}-{now}", "map_render_immediate",
                   model.map_ribbon, dict(MapMode=mode, mapMessage=1, map_message_deadline=40,
                                          newMapForce=1, map_yard_redraw_pending=0),
                   soft=now, services="map-ribbon")
    for now, index in ((7299, 2), (7300, 2), (7301, 0)):
        yield Case("music-service-and-irq", f"theme-{now}", "TryAntTheme", model.theme,
                   dict(LastThemeTime=100, LastThemeSong=index), soft=now)
    for label, kind, resource, cached in (
        ("yard", 0, 1000, 1), ("house", 0, 1001, 0), ("cache-hit", 0, 1000, 0),
        ("foreign-kind", 2, 1000, 1), ("foreign-id", 0, 990, 1),
    ):
        yield Case("terrain-resource-setup", label, "OverlayTileSet", model.terrain,
                   dict(TERRAINset=7, Barrier=0, terrain_cache=cached), (kind, resource), services="terrain")
    yield Case("terrain-resource-setup", "outside", "OverlayOutsideTiles", model.terrain,
               dict(Barrier=0, TERRAINset=7, terrain_cache=1))
    for mode, ticks in ((0, 0), (0, 4099), (0, 4100), (2, 8099), (2, 8100), (3, 9999)):
        inputs = dict(CurGameType=mode, GameTime=ticks, MeHealth=73, OverallScore=0xBEEF,
                      HistStart=1, HistCnt=3, H_BHeal=[84] * 64, H_BFood=[13] * 64, H_RFood=[11] * 64,
                      TotalEggsLaidB=931, TotalEggsDiedB=241, BlackLost=203, RedLost=56,
                      BColoniesStarted=20, RColoniesStarted=12, BColoniesKilled=3,
                      YMapPopB=list(range(192)))
        yield Case("score-dialog", f"score-{mode}-{ticks}", "ScoreDialog", model.score, inputs, services="score")
    hist = {name: [i + 1] * 64 for i, name in enumerate(
        ("H_BPop", "H_RPop", "H_BFood", "H_RFood", "H_BHeal", "H_RHeal", "H_FoodA", "H_ADead", "H_PDead", "H_FDead"))}
    hist.update(OverallScore=33333, HistStart=2, HistCnt=3, BColoniesStarted=4, RColoniesStarted=8,
                BColoniesKilled=3, RColoniesKilled=2, BAntsEaten=1, BAntsExpired=2, BAntsKilled=3,
                RAntsEaten=4, RAntsExpired=5, RAntsKilled=6, TotalEggsLaidB=602, TotalEggsDiedB=116)
    for new_game in (0, 1, 2):
        yield Case("score-dialog", f"history-reset-{new_game}", "ClearHistory", model.clear_history, hist, (new_game,))


def animation_cases():
    base = dict(MePlane=2, MeLocX=20, MeLocY=20, MeType=0x10, MeDir=2, MeEgg=0,
                MapA=[0x50] * 8192, LifeA=[0] * 8192, MapB=[0] * 4096,
                LifeB=[0] * 4096, ExitMapB=[0] * 4096, TilesDugB=0,
                TileTotXB=0, TileTotYB=0, TileMassXB=0, TileMassYB=0,
                OptionStates=[1, 0], edit_view_columns_tiles=0, edit_view_rows_tiles=0)
    dirt = base["MapB"].copy()
    dirt[20 * 64 + 20] = 0x20
    occupied = base["LifeB"].copy()
    occupied[21 * 64 + 20] = 0x12
    for label, cause, plane, options, overrides in (
        ("combat", 0, 2, {}, {"MapB": dirt}),
        ("terrain-cycle", 2, 1, {}, {}),
        ("song-completes-before-motion", 2, 1, {"song_done": True}, {"OptionStates": [1, 1]}),
        ("foreground-flicker", 10, 1, {"front": True}, {}),
        ("foreground-frames", 3, 1, {"front": True}, {}),
    ):
        yield Case("yellow-fight-animation", label, "AnimYellowFight", animations.fight,
                   base | {"MePlane": plane} | overrides, (plane, 20, 20, 2, 0x10, cause),
                   services="animation", external=options)
    for label, overrides, seed, front in (
        ("two-stream-motion", {}, 0x94A113FA, False),
        ("foreground-digs", {"MapB": dirt}, 0x94A113FA, True),
        ("occupied-step", {"LifeB": occupied}, 0, False),
    ):
        yield Case("yellow-insane-animation", label, "AnimYellowInsane", animations.insanity,
                   base | overrides, (2, 20, 20, 2, 0x10), r=seed, services="animation", external={"front": front})
    tail_dirt = base["MapB"].copy()
    tail_dirt[20 * 64 + 21] = 0x20
    yield Case("yellow-insane-animation", "rotated-queen-tail-excavation", "AnimYellowInsane", animations.insanity,
               base | dict(MeType=0x60, MapB=tail_dirt), (2, 20, 20, 2, 0x60), r=47, services="animation")
    birth = base | dict(MeMode=1, MeNestStarted=0, MeWantFood=1, MeWarnHealth=30, MeHealth=37,
                        MeHealthCntDwn=24, MeGoalPlane=1, MeLastX=1, MeLastY=1, MeGoalX=0,
                        MeGoalY=0, MeCmd=1, MeMoveMe=1, MeDis=1, MePrevDis=1, MeSteps=1, MeCrazyCnt=1,
                        BpopT=2, CastePopB=[0, 0, 0, 0, 1, 0], BlkQueens=0, ListIndexB=0, MeColor=0)
    birth.update({"Blist" + name: [0] * 3 for name in "XYTMS"})
    for label, mode, event in (("respawn", 0, False), ("event-cuts-waits", 0, True), ("replacement", 1, False)):
        yield Case("birth-animation", label, "YellowBirth", animations.birth, birth,
                   (2, 18, 20, 0x10, mode), services="animation", external={"event": event, "song_done": True})


def commands():
    view = dict(MapMode=4, MapPlane=1, YardMode=1, OldMapPlane=3)
    for mode in (0, 1, 2, 3, 4, 8, 9):
        yield Case("view-commands", f"map-mode-{mode}", "SetMapModeAnt", model.map_mode,
                   view, (mode,), services="view", external={"map_open": True})
    for mode in (0, 1, 2, 3, 4):
        yield Case("view-commands", f"yard-mode-{mode}", "SetYardMode", model.yard_mode,
                   view, (mode,), services="view", external={"yard_open": True})
    for plane, point, delta in ((1, [5, 5], (3, 2)), (2, [62, 1], (8, -3)),
                                (3, [0, 62], (-2, 8)), (0, [10, 5], (0, 0))):
        data = dict(MapPlane=plane, MapPnt=point, edit_view_columns_tiles=20, edit_view_rows_tiles=12)
        yield Case("view-commands", f"scroll-plane-{plane}", "edit_scroll_and_redraw", model.scroll_edit,
                   data, delta, services="scroll", return_kind="s16")
    for plane, point in ((1, [-2, 62]), (2, [120, -3]), (3, [10, 13])):
        data = dict(MapPlane=plane, MapPnt=point, edit_view_columns_tiles=20, edit_view_rows_tiles=12)
        yield Case("view-commands", f"bound-plane-{plane}", "BoundEditPosition", model.bound_edit, data)
    yield Case("view-commands", "edit-mode", "SetEditMode", model.set_edit_mode, {"CurEditMode": 7}, (2,))
    for yard_mode in (0, 1, 3):
        inputs = view | dict(MapPlane=2, YardMode=yard_mode, CurEditMode=2, hScrollMax=30,
                             EditColumns=20, YMapPnt=[1, 4], CurYardPnt=[9, 8])
        yield Case("view-commands", f"select-yard-plane-{yard_mode}", "SetMapPlane", model.set_yard_plane,
                   inputs, (0,), services="yard-plane", external={"yard_open": True})
    tutor = dict(TutorCnt=7, TutHowLong=3, TutGiven=1, TutLesson=9, LessonTemp=7, TimeTemp=100, MapPnt=[3, 4])
    for label, inputs, now in (
        ("before-eighth-poll", {"TutorCnt": 6}, 101),
        ("unchanged-until-after-deadline", {}, 100),
        ("expire-scroll-observation", {}, 101),
        ("camera-completes-before-clock", {"MapPnt": [4, 4]}, 100),
        ("same-camera-sum", {"MapPnt": [2, 5]}, 100),
        ("issue-scroll-observation", {"TutGiven": 0}, 100),
        ("counter-1024-is-a-poll", {"TutorCnt": 1023}, 100),
        ("wrap-poll", {"TutorCnt": 1024}, 100),
    ):
        yield Case("tutorial-observations", label, "RunTutor", model.tutorial_poll, tutor | inputs,
                   mac=now, services="tutor")
    for value in (0, 1):
        state = dict(GamePaused=1 - value, CurGameTool=2, OptionStates=[0] * 5, editMessage=1, mapMessage=1,
                     edit_message_deadline=41, map_message_deadline=41, edit_message_dirty=0,
                     map_yard_redraw_pending=0)
        yield Case("input-and-controls", f"set-pause-{value}", "SetPause", model.pause, state, (value,),
                   services="pause")
    for family, entry, base_code in (("caste", "ProcCasteEvent", 0x1303), ("mode", "ProcModeEvent", 0x1203)):
        for action, code in (("automatic", 1), ("manual", 2), (0, 3), (2, 5)):
            data = {family.capitalize() + "Auto": int(action != "automatic"), family + "Set": 1,
                    family + "Levels": [51, 52, 53], family + "SetLevels": list(range(9))}
            yield Case("input-and-controls", f"{family}-{action}", entry, model.allocation_control,
                       data, (0x2200, 0x8100), model_args=(family, action), services="allocation",
                       external={"code": base_code + code})
    for mode, button in ((0, 8), (1, 8), (2, 8), (1, 9), (2, 10)):
        yield Case("input-and-controls", f"yard-button-{mode}-{button}", "ProcYardEvent", model.yard_control,
                   dict(YardMode=mode, MapMode=0, MapPlane=0), (0x2200, 0x8100),
                   model_args=(button,), services="yard-control",
                   external={"yard_open": True, "event": [0, 0, 0, 0, 0, 0, 0x1900 + button, 0]})
    for width, h, v, modifiers in ((640, 180, 95, 0), (640, 180, 95, 0x2000),
                                  (640, 1, 1, 0), (640, 169, 66, 0), (320, 95, 58, 0x4000)):
        yield Case("input-and-controls", f"yard-point-{width}-{h}-{v}-{modifiers}", "YardArea", model.yard_area,
                   dict(YMapPnt=[3, 5], gfx_screen_width_pixels=width, map_viewport_rect=[0, 0, 640, 400]),
                   (0x2200, 0x8100), model_args=(h, v, modifiers), services="yard-point",
                   external={"event": [0, 0, 0, modifiers, h, v, 0x1902, 0]})
    for s in (1, 0x8000):
        yield Case("modal-rng", f"spider-popup-{s}", "SpiderDialog", model.spider_popup, {},
                   services="spider-popup", s=s)
    for cause in range(11):
        inputs = dict(MePlane=1, MeLocX=20, MeLocY=20, MeDir=4, MeType=0x10,
                      MeStartedFight=0, MeMode=1, CurGameType=1, MeDropAlarm=0,
                      OptionStates=[0] * 6, BAntsEaten=2, BAntsKilled=3, BAntsExpired=4,
                      IsGameOver=0, BlackWon=1, ListIndexA=0, ListIndexB=0, ListIndexR=0,
                      AlistT=[0], BlistT=[0], RlistT=[0])
        yield Case("modal-rng", f"death-cause-{cause}", "YellowDeath", model.yellow_death,
                   inputs, (cause,), services="yellow-death")
    for effect, label, music, polls, result in (
        ("modal-rng", "disabled-music-still-selects", 0, [1], 0),
        ("modal-rng", "wait-select-once", 1, [0, 1, 1], 0),
        ("outcome-commands", "scenario-cancel-quits", 0, [1], -1),
        ("outcome-commands", "scenario-success-resumes", 1, [1], 0),
    ):
        yield Case(effect, label, "EndGameDialog", model.result_dialog,
                   dict(OptionStates=[0, music], BlackWon=1, CurGameType=2, OverallScore=0xBEEF),
                   services="end-game", external={"song_polls": polls, "scenario_result": result})
    yield Case("modal-rng", "theme-on-close-iteration", "EndGameDialog", model.result_dialog,
               dict(OptionStates=[0, 0], BlackWon=1, CurGameType=2, OverallScore=0xBEEF),
               services="end-game", external={"song_polls": [1], "scenario_result": 0, "close_at": 0})
    for mode in (0, 1, 3):
        yield Case("full-game-payoff-view", f"payoff-yard-mode-{mode}", "DrawSimPayoff", model.payoff,
                   dict(MapPlane=0, MapMode=0, YardMode=mode), services="payoff", external={"yard_open": True})
    state = dict(MapPlane=2, MapMode=2, YardMode=3, OldMapPlane=3, EditColumns=20, CurEditMode=2,
                 hScrollMax=30, YMapPnt=[1, 4], CurYardPnt=[9, 8])
    yield Case("full-game-payoff-view", "payoff-moves-plane-and-runs-until-deadline", "DrawSimPayoff", model.payoff,
               state, services="payoff", external={"yard_open": True, "change_plane": True,
                                                   "payoff_wait": [9, 1, 2, 1, 3, 184]})


def sound_cases():
    cells = [0] * 8192
    for x in range(100):
        cells[x * 64 + 2] = 0x74 + (x % 3)
    water = dict(TERRAINset=0, RainOn=1, ClearRainFlag=0, WaterTable=4, MapA=cells,
                 RxTab=list(range(100)), RyTab=[2] * 100)
    for label, house, seed in (("rain-sounds", 0, 25), ("silent-rain", 0, 13), ("rain-house", 1, 25)):
        yield Case("in-step-sound-rng", label, "DoWater", model.water, water | {"TERRAINset": house}, s=seed)
    feed = dict(SpidX=320, SpidY=320, SpidDir=2, SpidOn=1, SMode=3, MeMode=0, Starg=-2,
                Scycle2=1, EatCnt=11, SpidBurpCnt=1, TERRAINset=0, MapA=[0x18] * 8192,
                OptionStates=[0, 0, 0, 0, 0, 1], MeSMode=0, DdPtr=0, DeadX=[0] * 100,
                DeadY=[0] * 100, LifeA=[0] * 8192)
    for label, count, seed, silly in (
        ("feed-silent", 11, 1, 1), ("feed-sound-frequency", 11, 0x8000, 1),
        ("feed-no-coin", 12, 1, 1), ("burp", 0, 1, 1), ("burp-disabled", 0, 1, 0),
    ):
        yield Case("in-step-sound-rng", label, "MoveSpider", model.spider_feed,
                   feed | {"EatCnt": count, "OptionStates": [0] * 5 + [silly]}, s=seed, services="feed")
    state = dict(MapPlane=1, MapA=[0] * 8192, LifeA=[0] * 8192, SpidX=0, SpidY=0)
    for occupied in (False, True):
        life = [0] * 8192
        life[20 * 64 + 20] = 8 if occupied else 0
        yield Case("in-step-sound-rng", f"wall-occupied-{occupied}", "DropWall", model.wall,
                   state | {"LifeA": life, "ExpSubStates": [0, 1]}, (20, 20, 20, 20))
    for mode in (0, 1):
        yield Case("in-step-sound-rng", f"kill-mode-{mode}", "ExpKillAnts", model.kill_tool,
                   state | {"ExpSubStates": [0] * 6 + [mode]}, (20, 20))
    for seed, prey in ((4, 0x10), (1, 0x90)):
        occupied = state["LifeA"].copy()
        occupied[20 * 64 + 20] = prey
        yield Case("in-step-sound-rng", f"antlion-prey-{prey}", "DoAntLions", model.lion_prey,
                   state | dict(LionIndex=1, LionListX=[20], LionListY=[20], LionListM=[0],
                                LionListS=[0], LionListT=[0], LifeA=occupied, ListIndexA=0,
                                BAntsEaten=3, RAntsEaten=4), s=seed, services="lion")


def human_cases():
    base = dict(BoyX=250, BoyY=120, BoyDir=2, BoyFrame=0, BoyPx=6, BoyPy=8, BoyTurnCnt=4,
                BoyStandCnt=1, BoyHere=1, BoyIsMowing=0, LastMowX=6, LastMowY=8, YardCycle=1,
                BoyMessOn=0, BoyMsgOffset=0, BoyMsgCnt=0, FootHere=0, FootTog=0, NodeNum=38,
                CurGameType=2, RainOn=0, CurYardPnt=[2, 2], YMapPopB=[0] * 192, YMapPopR=[0] * 192)
    for label, seed, changes in (
        ("outside-first-message", 450, {}), ("outside-second-message", 150, {}),
        ("outside-variant", 25, {}), ("outside-scenario-after-two-rolls", 13, {"CurGameType": 3}),
        ("outside-rain-transition", 13, {"RainOn": 1}),
        ("outside-turn-before-message", 13, {"BoyTurnCnt": 0, "BoyStandCnt": 0}),
        ("outside-foot-throttle", 450, {"FootHere": 1}),
        ("mowing-two-messages", 0, {"BoyHere": 3, "BoyIsMowing": 1}),
        ("mowing-random-variant", 50, {"BoyHere": 3, "BoyIsMowing": 1}),
        ("mowing-message-six", 8200, {"BoyHere": 3, "BoyIsMowing": 1}),
    ):
        yield Case("human-text-and-audio", label, "SimKidOutside", model.human_outdoors, base | changes, s=seed)
    indoor = {key: base[key] for key in ("BoyX", "BoyY", "BoyDir", "BoyFrame", "BoyPx", "BoyPy", "BoyHere",
                                        "BoyMessOn", "BoyMsgOffset", "BoyMsgCnt", "FootHere", "FootTog", "CurYardPnt")}
    for node, count, seed, mode in ((8, 5, 3, 0), (8, 5, 1, 0), (20, 2, 1, 0), (20, 5, 1, 1),
                                    (21, 0, 1, 0), (21, 2, 1, 2)):
        yield Case("human-text-and-audio", f"inside-{node}-{count}-{seed}-{mode}", "SimKidInside",
                   model.human_indoors, indoor | dict(NodeNum=node, NodeCnt=count, MapMode=0,
                                                     YardMode=mode, ForSaleState=0), s=seed)


def schedules():
    base = dict(GameSpeed=1, GamePaused=0, MeMoveMe=0, CurGameTool=-1, YardMode=3,
                main_iteration_count=42, main_cycle_phase=63, map_background_redraw_phase=1,
                map_background_redraw_blocked=0)
    for label, inputs, flags, soft in (
        ("normal-background-ribbon", {}, {}, 40),
        ("slow-front-yard-refresh", {"GameSpeed": 0}, {"front": True}, 72),
        ("pause-draws-without-step", {"GamePaused": 1, "YardMode": 2}, {}, 40),
        ("pause-walker-steps", {"GamePaused": 1, "MeMoveMe": 1, "CurGameTool": 9}, {}, 40),
        ("pause-tool-10-blocks", {"GamePaused": 1, "MeMoveMe": 1, "CurGameTool": 10}, {}, 40),
        ("ultra-step-skips-redraw", {"GameSpeed": 3, "main_cycle_phase": 3}, {}, 40),
        ("ultra-admits-redraw", {"GameSpeed": 3, "main_cycle_phase": 4}, {}, 40),
        ("fast-all-windows-closed", {"GameSpeed": 2}, {"map_open": False, "yard_open": False, "edit_open": False}, 40),
        ("background-blocked-and-stamp-rollback", {"map_background_redraw_blocked": 1}, {"yard_stamp": 80}, 40),
    ):
        external = dict(map_open=True, yard_open=True, edit_open=True, yard_stamp=0) | flags
        yield Case("redraw-clock", label, "main", model.outer_pass, base | inputs, (0, 0, 0),
                   soft=soft, services="scheduler", external=external)


def directed():
    yield from animals()
    yield from yard()
    yield from balloons()
    yield from misc()
    yield from animation_cases()
    yield from commands()
    yield from sound_cases()
    yield from schedules()
    yield from human_cases()
