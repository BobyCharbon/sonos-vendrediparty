"""Lecture Web Audio réelle, y compris les MP3, avec des transitions de table déterministes."""
import pytest

pytest.importorskip("playwright.sync_api")
from helpers import Server


@pytest.fixture(scope="module")
def server():
    s = Server()
    try:
        yield s
    finally:
        s.stop()


@pytest.fixture
def player(page, server):
    page.route("**/sound-check", lambda route: route.fulfill(content_type="text/html", body="""
      <button id="ready">Prêt</button><main></main>
      <script src="/static/poker-victory.js"></script>
      <script src="/static/game-audio.js?v=test"></script>
    """))
    page.goto(server.url + "/sound-check")
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.evaluate("""() => {
      window.starts = []; window.loops = new Set(); window.decoded = [];
      const proto = AudioBufferSourceNode.prototype, start = proto.start, stop = proto.stop;
      proto.start = function(...args) {
        start.apply(this,args);
        if (this.loop) { loops.add(this); return; }
        const [,offset,duration] = args;
        const b = this.buffer, samples = b.getChannelData(0).subarray(offset*b.sampleRate, (offset+duration)*b.sampleRate);
        if (!samples.some(x => Math.abs(x) > .01)) throw Error('Extrait muet');
        starts.push(offset);
      };
      proto.stop = function(...args) { loops.delete(this); return stop.apply(this,args); };
      const decode = AudioContext.prototype.decodeAudioData;
      AudioContext.prototype.decodeAudioData = async function(data) {
        const buf = await decode.call(this,data); decoded.push(buf.duration); return buf;
      };
      window.send = (g,turn='') => { GameAudio.observe(g,turn); GameAudio.display(true); };
      window.setup = (type,state={}) => {
        window.g = {id:123,type,round:1,phase:'play',me:{pid:'me'},...state}; send(g);
        document.querySelector('main').innerHTML = GameAudio.button() + GameAudio.musicButton();
      };
    }""")
    yield page
    assert not errors


def ready(page, js):
    page.evaluate(js)
    page.click("#ready")
    page.wait_for_function("decoded.some(d => d > 40)", timeout=6000)


@pytest.mark.parametrize("kind", ["president", "blackjack", "poker"])
def test_music_is_optional_and_stops_with_the_game(player, kind):
    p = player
    ready(p, f"setup('{kind}')")
    assert p.evaluate("[decoded.length, loops.size, starts.length]") == [1, 0, 0]
    p.click("[data-table-music]")
    p.wait_for_function("loops.size === 1", timeout=6000)
    p.evaluate("send(g); send(g)")
    assert p.evaluate("loops.size") == 1
    p.click("[data-game-sound]")
    assert p.evaluate("loops.size") == 0
    p.click("[data-game-sound]")
    assert p.evaluate("loops.size") == 1
    p.evaluate("send({...g, paused:{by:'Léa'}})")
    assert p.evaluate("loops.size") == 0
    p.evaluate("send(g)")
    assert p.evaluate("loops.size") == 1
    p.evaluate("GameAudio.display(false)")
    assert p.evaluate("loops.size") == 0
    p.evaluate("GameAudio.display(true); GameAudio.observe(null,'')")
    assert p.evaluate("loops.size") == 0


def test_poker_turn_waits_for_the_cards_and_wins_scale(player):
    p = player
    ready(p, "setup('poker')")
    p.evaluate("send(g,'main1')")
    assert p.evaluate("starts") == []
    p.evaluate("GameAudio.sfx('ready'); send(g,'main1'); GameAudio.sfx('ready')")
    assert p.evaluate("starts.length") == 1
    p.evaluate("for (let n of [0,3,9]) GameAudio.sfx('victory',n)")
    assert p.evaluate("new Set(starts).size") == 5
    p.click("[data-game-sound]")
    p.evaluate("GameAudio.sfx('allin')")
    assert p.evaluate("starts.length") == 5


def test_president_exchange_special_trick_and_crown_once(player):
    p = player
    ready(p, "setup('president',{phase:'exchange',president:{seats:[{pid:'me'}]}})")
    p.evaluate("""g.phase='play'; g.president.swap={key:'s'}; send(g); send(g);
       g.president.closed={key:'x',reason:'square'}; send(g); send(g);
       g.president.seats[0].place=1; send(g); send(g);""")
    assert p.evaluate("[starts.length,new Set(starts).size]") == [4, 4]


def test_blackjack_bust_only_once_and_no_replay_on_reconnect(player):
    p = player
    ready(p, """setup('blackjack',{bj:{seats:[{pid:'me',hand:{cards:['7S','9C'],status:'playing',bet:10}}]}})""")
    p.evaluate("""const h=g.bj.seats[0].hand; h.cards.push('QD'); h.status='bust'; send(g); send(g);""")
    assert p.evaluate("starts.length") == 2
    p.evaluate("""g.phase='results'; g.bj.seats[0].hand.result='lose'; send(g); send(g);
                  GameAudio.observe(null,''); send(g)""")
    assert p.evaluate("starts.length") == 3  # la carte du croupier, sans 2e défaite


def test_real_poker_drawer_and_dealing_play_the_local_tracks(gpu_browser, server):
    from helpers import Phone
    from tests.e2e.test_poker_table import Table, TUTO_SEEN

    phone = Phone(gpu_browser, server, "Lea")
    phone.ctx.add_init_script(TUTO_SEEN)
    page = phone.page
    try:
        table = Table(server, phone, 2, size=2)
        phone.join(table.code)
        page.evaluate("""() => {
          window.hits = []; window.musicPlaying = false;
          const proto = AudioBufferSourceNode.prototype, start = proto.start, stop = proto.stop;
          proto.start = function(...args) {
            start.apply(this,args);
            if (this.loop) window.musicPlaying = true; else hits.push(args[1]);
          };
          proto.stop = function(...args) {
            if (this.loop) window.musicPlaying = false;
            stop.apply(this,args);
          };
        }""")
        phone.tap(".pk-sheet-x")
        phone.tap(".g-burger")
        phone.tap("#gDrawer [data-table-music]")
        page.wait_for_function("window.musicPlaying")
        phone.tap("#gDrawer [data-gdrawer=close]")
        phone.tap('.pk-actions [data-pk="start"]')
        page.wait_for_function("new Set(hits).size >= 3", timeout=10000)
        phone.tap("#gTop [data-game-sound]")
        assert not page.evaluate("window.musicPlaying")
        assert not phone.errors
    finally:
        phone.close()


def test_music_does_not_follow_the_player_out_of_the_table(player):
    p = player
    ready(p, "setup('president',{phase:'lobby',president:{seats:[]}})")
    p.evaluate("send(g); send(g)")
    assert p.evaluate("starts") == []
    p.click("[data-table-music]")
    p.wait_for_function("loops.size === 1", timeout=6000)
    p.evaluate("""Object.defineProperty(document,'hidden',{value:true,configurable:true});
        document.dispatchEvent(new Event('visibilitychange')); send({...g,phase:'play'})""")
    assert p.evaluate("[loops.size, starts.length]") == [0, 0]
    p.evaluate("""delete document.hidden; document.dispatchEvent(new Event('visibilitychange'))""")
    p.wait_for_function("loops.size === 1")
    p.evaluate("setup('quiz')")
    assert p.evaluate("[loops.size, starts.length, GameAudio.musicButton()]") == [0, 0, ""]


def test_failed_download_keeps_the_turn_signal_and_controls(player):
    p = player
    p.route("**/*.mp3*", lambda route: route.abort())
    p.evaluate("""() => { setup('president',{president:{seats:[]}});
        window.tones = 0;
        const Original = AudioContext;
        window.AudioContext = class extends Original {
          constructor() { super(); window.output = this; }
        };
        const start = OscillatorNode.prototype.start;
        OscillatorNode.prototype.start = function(...args) { tones++; start.apply(this,args); }; }""")
    with p.expect_event("requestfailed"):
        p.click("#ready")
    p.wait_for_function("output.state === 'running'")
    p.evaluate("send(g,'tour')")
    assert p.evaluate("tones") == 2
    p.click("[data-game-sound]")
    p.evaluate("send(g,'tour2')")
    assert p.evaluate("tones") == 2
