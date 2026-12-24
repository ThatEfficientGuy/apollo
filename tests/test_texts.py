"""Working inside a text by voice (server/texts.py): what is understood, and
what becomes of the text in a made-up box that marks and types as the real
ones do (Notepad \\r\\n, WordPad \\r, a browser \\n; looked at on 2026-12-23)."""

import asyncio
import functools
import json

import pytest
from real_lines import real

from freefall.instant import InstantError, Intent
from freefall.server import everyday, texts, windows_tasks


def waits(test):
    @functools.wraps(test)
    def run(*a, **k):
        return asyncio.run(asyncio.wait_for(test(*a, **k), 30))

    return run


LIST = "Shopping for the week\nbread\nmilk\nbanana\n\nWe need a banana cake for Sarah. Please buy the ingredients before Friday! Hello to everyone.\n\nThe third paragraph is short."


class Box:
    """A text box: what is marked, and what is typed over it."""

    capabilities = {"paste"}

    def __init__(self, text=LIST, cut="\n", program="notepad.exe", kind=50030, read_only=False, stubborn=False, cursor=0):
        self.text, self.a, self.z, self.program, self.kind, self.read_only, self.stubborn = text.replace("\n", cut), 0, 0, program, kind, read_only, stubborn
        self.look = {"bold": False, "italic": False, "underlined": False}
        self.cut, self.lines, self.clip, self.timings, self.own_text, self.empties, self.last, self.before = cut, [], "", [], set(), False, "", []
        self.a = self.z = cursor

    def front_app(self):
        return "Notepad"

    async def control(self, *args):
        assert args[0] == "text"
        if args[1] == "state":
            return {"ok": True, "text": self.text, "selected": self.text[self.a : self.z], "before": self.a, "class": "Edit" if self.program == "notepad.exe" else "", "program": self.program, "kind": self.kind, "read_only": self.read_only}
        if args[1] == "select":
            first, n, last, m, part = args[2:]
            a, z = self._nth(first, int(n)), self._nth(last, int(m))
            if a is None or z is None:
                return {"ok": False, "error": "not_there"}
            z += len(last)
        else:
            a, z, part = int(args[2]), int(args[3]), args[4]
        if self.stubborn:
            return {"ok": True, "meant": self.text[a:z], "selected": "something else"}
        self.a, self.z = (a, a) if part == "before" else (z, z) if part == "after" else (a, z)
        return {"ok": True, "meant": self.text[a:z], "selected": self.text[self.a : self.z], "look": dict(self.look)}

    def _nth(self, what, n):
        i = self.text.find(what)
        while i >= 0 and n:
            n, i = n - 1, self.text.find(what, i + len(what))
        return i if i >= 0 else None

    def _over(self, new):
        self.before.append(self.text)
        self.text = self.text[: self.a] + new.replace("\n", self.cut) + self.text[self.z :]
        self.a = self.z = self.a + len(new.replace("\n", self.cut))

    async def raw(self, lines):
        real(lines)
        for line in lines:
            self.lines.append(line)
            if line.startswith("type "):
                assert not json.loads(line[5:]).endswith("\n"), "Return would be pressed"
                self._over(json.loads(line[5:]))
            elif line == "press backspace":
                self._over("")
            elif line == "press control+x":
                self.clip = self.text[self.a : self.z]
                self._over("")
            elif line == "press control+b":
                self.look["bold"] = not self.look["bold"]
            elif line == "press control+z":
                self.text = self.before.pop() if self.before else self.text
            elif line == "press control+c":
                self.clip = self.text[self.a : self.z]


@pytest.fixture
def box(monkeypatch):
    def make(*a, **k):
        x = Box(*a, **k)
        monkeypatch.setattr(everyday, "control", x.control)
        monkeypatch.setattr(windows_tasks, "check", lambda s: None)
        return x

    return make


async def do(x, said):
    how = texts.understood(said)
    assert how is not None, f"not understood: {said}"
    return await texts.run(x, x, Intent("texts", text=said, keys=how))


# ---------------------------------------------------------------- understood


@pytest.mark.parametrize(
    "said, marked",
    [
        ("select the last word", "short"), ("select the second line", "bread"), ("select the third sentence", "milk"), ("select the last paragraph", "The third paragraph is short."), ("highlight the first two words", "Shopping for"),
        ("select from bread to banana", "bread\nmilk\nbanana"), ("select the word cake", "cake"), ("select the sentence with ingredients", "Please buy the ingredients before Friday!"), ("select the paragraph about Sarah", "We need a banana cake for Sarah. Please buy the ingredients before Friday! Hello to everyone."),
        ("sélectionne la dernière phrase", "The third paragraph is short."), ("sélectionne le deuxième paragraphe", "We need a banana cake for Sarah. Please buy the ingredients before Friday! Hello to everyone."), ("sélectionne de bread à milk", "bread\nmilk"),
        ("select lines 2 to 4", "bread\nmilk\nbanana"), ("select line 3", "milk"), ("select everything after hello", "to everyone.\n\nThe third paragraph is short."), ("select everything after friday", "Hello to everyone.\n\nThe third paragraph is short."), ("select everything before milk", "Shopping for the week\nbread"), ("select the banana line", "banana"), ("sélectionne la ligne 3", "milk"), ("select the title", "Shopping for the week"), ("find the word banana", "banana"), ("select this paragraph", "Shopping for the week\nbread\nmilk\nbanana"),
    ],
)  # fmt: skip
@waits
async def test_the_piece_that_is_meant_is_marked(box, said, marked):
    for cut in ("\n", "\r\n", "\r"):
        x = box(cut=cut)
        told = await do(x, said)
        assert x.text[x.a : x.z] == marked.replace("\n", cut) and "selected" in told


@pytest.mark.parametrize(
    "said",
    ["select everything", "select all", "copy it", "copy that", "delete it", "cut this", "delete the file", "copy the link", "select the first result", "select all the pictures", "go to the end", "go back", "go to YouTube", "go to workspace 3", "translate this into French", "make it shorter",
     "read this to me", "change the volume to 30", "sort by date", "make the text bigger", "put Brave on the left", "delete the last message", "replace the snowman with a penguin in the picture", "make a list of the planets", "select the second tab", "play the last song", "make it blue", "write hello", "write a poem about the first snow", "how many days are there in a year"],
)  # fmt: skip
def test_the_rest_goes_the_usual_way(said):
    assert texts.understood(said) is None


# --------------------------------------------------------------- what becomes


@pytest.mark.parametrize(
    "said, start, end",
    [
        ("delete the second line", "a\nb\nc", "a\nc"), ("delete the last line", "a\nb\nc", "a\nb"), ("delete the second paragraph", "one\n\ntwo two\n\nthree", "one\n\nthree"), ("remove the last word", "one two three.", "one two."),
        ("delete the first sentence", "It rains. We stay.", "We stay."), ("delete the word two", "one two three", "one three"), ("supprime la dernière phrase", "Il pleut. On reste.", "Il pleut."), ("delete the sentence with rain", "We go. The rain stops. We stay.", "We go. We stay."),
        ("replace banana with apple", "Banana cake, a banana.", "Apple cake, a apple."), ("replace all bananas with apples", "bananas and bananas", "apples and apples"), ("remplace lundi par mardi", "à lundi ! Lundi", "à mardi ! Mardi"), ("replace banana with apple", "BANANA, bananas, Bananas and Sarah's banana", "APPLE, apples, Apples and Sarah's apple"), ("replace Sarah with Tom", "for Sarah", "for Tom"), ("find milk and replace it with tea", "milk, please", "tea, please"),
        ("put a comma after bread", "bread milk", "bread, milk"), ("add an exclamation mark at the end of the title", "My list.\nbread", "My list!\nbread"), ("write bananas after milk", "milk and bread", "milk bananas and bread"), ("add please at the end of the first sentence", "Call me. Bye", "Call me please. Bye"), ("insert a line after bread", "bread\nmilk", "bread\n\nmilk"), ("insert an empty line before the second line", "a\nb", "a\n\nb"), ("ajoute une virgule après pain", "pain lait", "pain, lait"),
        ("add eggs to the list", "To buy\n- bread\n- milk\n\nBye now.", "To buy\n- bread\n- milk\n- eggs\n\nBye now."), ("add tea and coffee to the shopping list", "1. Bread\n2. Milk", "1. Bread\n2. Milk\n3. Tea\n4. Coffee"), ("ajoute du pain à la liste", "lait\nthé", "lait\nthé\npain"), ("take milk off the list", "- bread\n- milk\n- tea", "- bread\n- tea"),
        ("write See you soon! at the end", "Hello.\nBye.\n", "Hello.\nBye.\nSee you soon!\n"), ("add a smiley at the end", "Hello", "Hello 🙂"),
        ("delete the milk line", "bread\nmilk and tea\neggs", "bread\neggs"), ("swap the first and the second line", "a\nb\nc", "b\na\nc"), ("swap lines 1 and 3", "a\nb\nc", "c\nb\na"), ("put the last sentence first", "One. Two. Three.", "Three. One. Two."), ("inverse la première et la dernière ligne", "a\nb\nc", "c\nb\na"),
        ("make the title uppercase", "my list\nbread", "MY LIST\nbread"), ("put the word bread in capital letters", "my bread", "my BREAD"), ("capitalize the word sarah", "for sarah", "for Sarah"), ("mets la première ligne en majuscules", "été\nb", "ÉTÉ\nb"), ("make it lowercase", "LOUD Text", "loud text"), ("replace all bananas with apples", "a banana, my banana", "a apple, my apple"), ("sort the list", "To buy:\npear\nfig", "To buy:\nfig\npear"),
        ("put quotes around the word cake", "a cake", 'a "cake"'), ("put brackets around the last word", "see below", "see [below]"),
        ("make this a bullet list", "bread\nmilk", "- bread\n- milk"), ("turn this into a numbered list", "- bread\n- milk\n\n- eggs", "1. bread\n2. milk\n\n- eggs"), ("number everything", "a\n\nb", "1. a\n\n2. b"), ("make this a list", "bread, milk and eggs", "- bread\n- milk\n- eggs"), ("number the lines", "a\nb", "1. a\n2. b"), ("mets ça en liste à puces", "a\nb", "- a\n- b"),
        ("sort the lines", "pear\nApple\nfig", "Apple\nfig\npear"), ("sort the list from z to a", "a\nc\nb", "c\nb\na"), ("trie les lignes", "éclair\nzoo\nabri", "abri\nzoo\néclair"), ("remove the empty lines", "a\n\n\nb", "a\nb"), ("remove the duplicate lines", "a\nb\na", "a\nb"), ("join the lines", "a\nb\nc", "a b c"),
        ("duplicate the second line", "a\nb\nc", "a\nb\nb\nc"), ("move the last line up", "a\nb\nc", "a\nc\nb"), ("move the first line down", "a\nb\nc", "b\na\nc"), ("move the last paragraph to the top", "one\n\ntwo\n\nthree", "three\n\none\n\ntwo"), ("move the second line to the end", "a\nb\nc", "a\nc\nb"),
    ],
)  # fmt: skip
@waits
async def test_what_becomes_of_the_text(box, said, start, end):
    for cut in ("\n", "\r\n"):
        x = box(start, cut=cut)
        told = await do(x, said)
        assert x.text == end.replace("\n", cut), told
        assert "undo" in told


@waits
async def test_only_the_marked_part_changes(box):
    x = box("pear\napple\n\nzoo\nbee")
    x.a, x.z = 0, 10
    await do(x, "sort these lines")
    assert x.text == "apple\npear\n\nzoo\nbee"
    x.a, x.z = 2, 4  # one word of a line: the lines are meant
    x.text = "pear\napple"
    await do(x, "number the lines")
    assert x.text == "1. pear\n2. apple"
    x.text = "apple\npear\n\nzoo\nbee"
    x.a, x.z = 12, 15
    assert await do(x, "how many letters are in the selection") == "3 characters in the selection."


@waits
async def test_the_cursor_copy_and_count(box):
    x = box()
    assert "after “cake”" in await do(x, "put the cursor after the word cake") and x.a == x.z == LIST.index("cake") + 4
    await do(x, "go to line 3")
    assert x.a == x.z == LIST.index("milk")
    await do(x, "put the cursor at the end of the second paragraph")
    assert x.a == LIST.index("everyone.") + 9
    assert "Copied “milk”" in await do(x, "copy the third line") and x.clip == "milk" and x.text == LIST
    assert "Cut" in await do(x, "cut the last sentence") and x.clip.strip() == "The third paragraph is short."
    x = box("One two. Three four five.\nSix")
    x.a = x.z = 0
    assert await do(x, "how many words are there") == "6 words." and await do(x, "count the lines") == "2 lines." and await do(x, "combien de phrases y a-t-il") == "3 sentences."
    assert await do(x, "what does the second sentence say") == "Three four five."
    assert await do(box("Two tickets, no tickets."), "how many times is the word tickets there") == "“tickets” is there twice."
    assert await do(box("Tea, tea and a team."), "how many times does tea appear") == "“tea” is there twice."


# ----------------------------------------------------------------- never blind


@waits
async def test_nothing_is_changed_when_the_marking_is_not_sure(box):
    x = box(stubborn=True)
    with pytest.raises(InstantError, match="Nothing was changed"):
        await do(x, "delete the second paragraph")
    assert x.text == LIST and not x.lines


@waits
async def test_what_is_not_there_is_said(box):
    x = box()
    for said, why in (("select the word tiger", "tiger"), ("delete the ninth paragraph", "only 3 paragraphs"), ("replace tiger with lion", "tiger"), ("select from bread to tiger", "tiger")):
        with pytest.raises(InstantError, match=why):
            await do(x, said)
    assert x.text == LIST and not x.lines


@waits
async def test_a_page_is_read_and_copied_never_changed(box):
    x = box(program="brave.exe", kind=50030, read_only=True)
    assert "Copied" in await do(x, "copy the second paragraph") and x.clip.startswith("We need")
    with pytest.raises(InstantError, match="not changed"):
        await do(x, "delete the second paragraph")


@waits
async def test_never_in_a_console_nor_a_password(box, monkeypatch):
    x = box(program="windowsterminal.exe")
    assert await do(x, "delete the last line") is None and not x.lines

    async def secret(*a):
        return {"ok": False, "error": "password"}

    monkeypatch.setattr(everyday, "control", secret)
    with pytest.raises(InstantError, match="password"):
        await do(x, "select the first word")


@waits
async def test_bold_only_where_there_is_bold(box):
    with pytest.raises(InstantError, match="no bold"):
        await do(box(), "make the title bold")
    x = box(program="wordpad.exe")
    assert "is bold" in await do(x, "make the title bold") and x.lines == ["press control+b"] and x.text[x.a : x.z] == "Shopping for the week"


@waits
async def test_the_model_changes_only_that_piece(box, monkeypatch):
    from freefall.server import drafts

    asked = []

    async def changed(session, draft, old, said, how):
        asked.append((old, said))
        return "Bonjour à tous."

    monkeypatch.setattr(drafts, "changed", changed)
    x = box("One. Hello to everyone.\n\nLast.")
    assert "Changed" in await do(x, "translate the second sentence into French")
    assert x.text == "One. Bonjour à tous.\n\nLast." and asked == [("Hello to everyone.", "translate it into French")]


@waits
async def test_this_with_nothing_selected_is_not_the_whole_text(box):
    x = box()
    for said in ("make it uppercase", "put quotes around it", "translate the selection into French"):
        with pytest.raises(InstantError, match="[Nn]othing is selected"):
            await do(x, said)
    assert x.text == LIST and not x.lines
    x = box(cursor=LIST.index("milk"))
    await do(x, "sort these lines")  # the lines around the cursor
    assert x.text.startswith("banana\nbread\nmilk\nShopping for the week\n\nWe need a banana")


@waits
async def test_a_line_number_counts_the_empty_ones_too(box):
    x = box()
    assert "line 6" in await do(x, "go to line 6") and x.a == LIST.index("We need")
    assert "empty" in await do(x, "go to line 5") and x.a == LIST.index("\n\nWe need") + 1
    await do(x, "select the sentence with banana")
    assert x.text[x.a : x.z] == "We need a banana cake for Sarah."  # not the "banana" of the list


@pytest.mark.parametrize("program, start", [("notepad.exe", LIST), ("wordpad.exe", LIST)])
@waits
async def test_undo_brings_the_text_back_every_step(box, program, start):
    texts._done.clear()
    x = box(start, program=program)
    x.owner = True
    steps = ["replace banana with apple", "delete the second line", "delete the last line", "make the title uppercase", "sort lines 2 to 4", "move the last paragraph to the top"]
    versions = [x.text]
    for said in steps:
        await do(x, said)
        versions.append(x.text)
    assert len(set(versions)) == len(steps) + 1
    for said, was in zip(("undo", "undo that", "put it back", "annule", "undo", "undo"), reversed(versions[:-1]), strict=True):
        intent = texts.read(x, said)
        assert intent is not None and intent.keys[0] == "undo"
        await texts.run(x, x, intent)
        assert x.text == was
    assert not any("\n" in json.loads(line[5:])[-1:] for line in x.lines if line.startswith("type "))
    assert texts.read(x, "undo") is None  # nothing of ours left


@waits
async def test_undo_leaves_a_text_that_changed_since(box):
    texts._done.clear()
    x = box("one two", program="notepad.exe")
    x.owner = True
    await do(x, "delete the word one")
    x.text = "two and more"
    with pytest.raises(InstantError, match="changed since"):
        await texts.run(x, x, texts.read(x, "undo"))
    assert x.text == "two and more"
    texts._done.clear()


@waits
async def test_find_and_the_next_one(box):
    x = box()
    x.owner = True

    async def said(t):
        return await texts.run(x, x, texts.read(x, t))

    assert "number 1 of 2" in await said("find banana") and x.a == LIST.index("banana")
    assert "number 2 of 2" in await said("next") and x.a == LIST.rindex("banana")
    assert "number 1 of 2" in await said("the next one") and "number 2 of 2" in await said("previous one")
    assert "number 2 of 2" in await said("select the second banana")
    assert texts.read(x, "find my keys on the screen please") is not None  # in an editor, it is the text that is searched
    x.front_app = lambda: "Brave"
    assert texts.read(x, "find banana") is None and texts.read(x, "next") is None


@waits
async def test_bold_is_never_taken_off_by_asking_for_it(box):
    x = box(program="wordpad.exe")
    assert "is bold" in await do(x, "make the title bold") and x.look["bold"]
    assert "already" in await do(x, "make the title bold") and x.look["bold"] and x.lines == ["press control+b"]
    assert "not bold any more" in await do(x, "remove the bold from the title") and not x.look["bold"]


@pytest.mark.parametrize("cut", ["\n", "\r\n", "\r"])
def test_what_is_typed_never_ends_in_a_line_break(cut):
    text = "a\n\nb\nlast\n".replace("\n", cut)
    for a in range(len(text) + 1):
        for z in range(a, len(text) + 1):
            if any(text[max(i - 1, 0) : i + 1] == "\r\n" for i in (a, z)):
                continue  # inside one line break: never a place
            for new in ("", "x", "x\n", "\nx", "x\ny\n", "x\n\n"):
                if new == "x\n\n" and not text[z:].strip():
                    continue  # two empty lines at the very end: the app asks, as before
                want = text[:a] + new.replace("\n", cut) + text[z:]
                i, k, put = texts._edges(text, a, z, new)
                assert text[:i] + put + text[k:] == want, (a, z, new)
                assert not put.endswith(("\n", "\r")) or not text[z:].strip() and (z > a or not text[:a].endswith(cut)), (a, z, new)


@waits
async def test_correcting_keeps_the_lines_that_are_right(box, monkeypatch):
    from freefall.server import rewrite

    async def correct(session, old):
        return old.replace("statoin", "station").replace("tiket", "ticket")

    monkeypatch.setattr(rewrite, "correct", correct)
    for program, writes in (("wordpad.exe", 2), ("notepad.exe", 1)):
        x = box("Bold title\nto the statoin\nfine\nwith a tiket", program=program)
        x.owner, texts._done[:] = True, []
        intent = texts.read(x, "correct the spelling")
        assert intent is not None and "Corrected" in await texts.run(x, x, intent)
        assert x.text == "Bold title\nto the station\nfine\nwith a ticket" and len([line for line in x.lines if line.startswith("type")]) == writes
        await texts.run(x, x, texts.read(x, "undo"))
        assert "statoin" in x.text and "tiket" in x.text
    x = box("all\nright", cut="\r\n")
    x.owner = True
    assert "no mistake" in await texts.run(x, x, texts.read(x, "correct the spelling")) and not x.lines


@waits
async def test_a_translation_keeps_every_line(box, monkeypatch):
    from freefall.server import rewrite

    asked = []

    async def ask(session, system, user, most, warmth=0.2):
        asked.append(user)
        return "1| À acheter :\n2| - lait" if len(asked) == 1 else "1| À acheter :\n2| - lait\n3| À bientôt !"

    monkeypatch.setattr(rewrite, "_ask", ask)
    x = box("To buy:\n- milk\n\n  See you soon!", cut="\r\n")
    x.owner = True
    assert "Changed" in await texts.run(x, x, texts.read(x, "translate everything into French"))
    assert x.text == "À acheter :\r\n- lait\r\n\r\n  À bientôt !" and asked[0] == "1| To buy:\n2| - milk\n3| See you soon!" and len(asked) == 2


@waits
async def test_the_date_goes_where_it_is_said(box):
    x = box("Dear Sarah", cursor=3)
    await do(x, "add the date at the end")
    assert x.text.startswith("Dear Sarah ") and x.text[-4:].isdigit()
    assert texts.understood("paste it after the first line") == ("paste", texts.Piece("nth", "line", 1), "after") and texts.understood("colle ça à la fin")[2] == "after"


@waits
async def test_the_whole_text_in_an_editor(box):
    x = box()
    x.owner = True
    assert "All of it" in await texts.run(x, x, texts.read(x, "copy everything")) and x.clip == LIST
    assert "everything" in await texts.run(x, x, texts.read(x, "clear the text")) and x.text == ""
    await texts.run(x, x, texts.read(x, "undo"))
    assert x.text == LIST
    assert await texts.run(x, x, texts.read(x, "is there a line about milk")) == "Yes: “milk”" and "No, " in await texts.run(x, x, texts.read(x, "does it say tiger"))
    x.front_app = lambda: "Brave"
    assert texts.read(x, "delete everything") is None


def test_a_text_written_together_keeps_its_versions(monkeypatch):
    from freefall.server import drafts

    class S:
        owner = True

        def front_app(self):
            return "Discord"

    drafts.begin("message", "idea", "Hello you. Bye.", "Discord", "Message")
    assert texts.read(S(), "delete the last sentence") is None and texts.read(S(), "select the last sentence") is not None
    drafts.forget()
    assert texts.read(S(), "delete the last sentence") is not None
