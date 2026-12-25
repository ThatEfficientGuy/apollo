@tool
extends RefCounted
## What Godot's own window is made of: every menu entry, button, tab and panel
## that is there now, with Godot's own words about it, its handbook, and what is
## under the mouse. Read from the editor each time, nothing is remembered. It
## presses only what it has just read there.

static var _book := {}  # Godot's handbook: name of a class -> what is said of it
static var _sought := false


static func _tidy(t: String) -> String:
	return " ".join(t.replace("&", "").replace("\n", " ").strip_edges().split(" ", false))


static func _keys(s: Shortcut) -> String:
	return s.get_as_text().replace(" - Physical", "") if s != null and s.has_valid_event() else ""


static func _where(c: Control) -> Array:
	var r := c.get_global_rect()
	var w := c.get_window()
	var at := r.position + (Vector2(w.position) if w != null else Vector2.ZERO)
	return [int(at.x), int(at.y), int(r.size.x), int(r.size.y)]


static func read() -> Dictionary:
	var base := EditorInterface.get_base_control()
	var out := {"menus": [], "buttons": [], "tabs": [], "window": _where(base), "language": TranslationServer.get_tool_locale()}
	_walk(base, out, 0, "")
	return out


static func _menu(p: PopupMenu, path: Array, shown: Array, seen: bool, out: Dictionary, deep: int) -> void:
	for i in p.item_count:
		var text := _tidy(p.get_item_text(i))
		if p.is_item_separator(i) or text == "":
			continue
		var there := _tidy(p.atr(p.get_item_text(i)))
		var inside := p.get_item_submenu_node(i)
		if inside != null and deep < 4:
			_menu(inside, path + [text], shown + [there], seen, out, deep + 1)
			continue
		var row := {"path": path + [text], "shown": shown + [there], "from": str(p.get_path()), "n": i, "keys": _keys(p.get_item_shortcut(i)), "on": not p.is_item_disabled(i), "tip": _tidy(p.get_item_tooltip(i)), "seen": seen}
		if p.is_item_checkable(i):
			row["ticked"] = p.is_item_checked(i)
		out["menus"].append(row)


## The panel a thing is in: the title of the nearest tab around it.
static func _walk(n: Node, out: Dictionary, deep: int, panel: String) -> void:
	if deep > 40:
		return
	if n is PopupMenu:
		var over := n.get_parent()
		var p := n as PopupMenu
		if over is MenuBar:
			var called := _tidy(p.title if p.title != "" else str(p.name))
			_menu(p, [called], [_tidy(p.atr(p.title if p.title != "" else str(p.name)))], true, out, 0)
		elif over is MenuButton:
			var b := over as MenuButton
			var called := _tidy(b.text if b.text != "" else b.tooltip_text)
			_menu(p, [called if called != "" else "?"], [_tidy(b.atr(b.text if b.text != "" else b.tooltip_text))], b.is_visible_in_tree(), out, 0)
		return
	if n is TabContainer:
		var t := n as TabContainer
		for i in t.get_tab_count():
			out["tabs"].append({"name": _tidy(t.get_tab_title(i)), "shown": _tidy(t.atr(t.get_tab_title(i))), "from": str(t.get_path()), "n": i, "now": t.current_tab == i, "seen": t.is_visible_in_tree(), "at": _where(t), "closed": t.is_tab_hidden(i)})
	elif n is BaseButton:
		var b := n as BaseButton
		var text := _tidy((b as Button).text) if b is Button else ""
		var tip := _tidy(b.tooltip_text)
		var short := b.shortcut.resource_name if b.shortcut != null else ""
		if b.is_visible_in_tree() and (text != "" or tip != "" or short != ""):
			out["buttons"].append({"name": short if text == "" and short != "" else text, "shown": _tidy(b.atr(text)), "tip": tip, "keys": _keys(b.shortcut), "from": str(b.get_path()), "at": _where(b), "on": not b.disabled, "down": b.button_pressed if b.toggle_mode else null, "panel": panel, "menu": b is MenuButton or b is OptionButton})
	for c in n.get_children(true):
		var inside := panel
		if n is TabContainer and c is Control and (n as TabContainer).get_tab_idx_from_control(c) >= 0:
			inside = _tidy((n as TabContainer).get_tab_title((n as TabContainer).get_tab_idx_from_control(c)))
		_walk(c, out, deep + 1, inside)


# ------------------------------------------------------------------ pressing it


static func _windows() -> Dictionary:
	var out := {}
	for w in EditorInterface.get_base_control().find_children("*", "Window", true, false):
		if (w as Window).visible and not w is Popup:
			out[str(w.get_path())] = _tidy((w as Window).atr((w as Window).title))
	return out


static func press(asked: Dictionary) -> Dictionary:
	var n := EditorInterface.get_base_control().get_node_or_null(NodePath(str(asked.get("from"))))
	var i := int(asked.get("n", -1))
	var before := _windows()
	var out := {}
	if n is PopupMenu and i >= 0 and i < (n as PopupMenu).item_count and _tidy((n as PopupMenu).get_item_text(i)) == asked.get("name"):
		var p := n as PopupMenu
		if p.is_item_disabled(i):
			return {"error": "it is grey now"}
		var id := p.get_item_id(i)
		p.id_pressed.emit(id)
		p.index_pressed.emit(i)
		await _a_moment()
		if is_instance_valid(p) and i < p.item_count and p.is_item_checkable(i):
			out["ticked"] = p.is_item_checked(i)
	elif n is TabContainer and i >= 0 and i < (n as TabContainer).get_tab_count():
		(n as TabContainer).current_tab = i
		await _a_moment()
		out["now"] = (n as TabContainer).current_tab == i
	elif n is BaseButton:
		var b := n as BaseButton
		if b.disabled or not b.is_visible_in_tree():
			return {"error": "it can't be pressed now"}
		if b is MenuButton:
			(b as MenuButton).show_popup()
		else:
			if b.toggle_mode:
				b.button_pressed = true if b.button_group != null else not b.button_pressed
			b.pressed.emit()
		await _a_moment()
		if is_instance_valid(b) and b.toggle_mode:
			out["down"] = b.button_pressed
	else:
		return {"error": "it is not there any more"}
	for w in _windows():
		if not before.has(w):
			out["window"] = _windows()[w]
	return out


static func _a_moment() -> void:
	for k in 3:
		await EditorInterface.get_base_control().get_tree().process_frame


## The Project Settings or Editor Settings, with only this one shown.
static func setting(asked: Dictionary) -> Dictionary:
	var kind := "EditorSettingsDialog" if asked.get("editor") else "ProjectSettingsEditor"
	var there := EditorInterface.get_base_control().find_children("*", kind, true, false)
	if there.is_empty():
		return {"error": "I do not find the settings"}
	var tabs := there[0].find_children("*", "TabContainer", true, false)
	if not tabs.is_empty():
		(tabs[0] as TabContainer).current_tab = 0
	for e in there[0].find_children("*", "LineEdit", true, false):
		var line := e as LineEdit
		if _near(line, "SectionedInspector") or line.placeholder_text.to_lower().contains("filter") or line.placeholder_text.to_lower().contains("search"):
			line.text = str(asked.get("words"))
			line.text_changed.emit(line.text)
			break
	await _a_moment()
	return {"open": (there[0] as Window).visible}


static func _near(n: Node, kind: String) -> bool:
	for k in 5:
		n = n.get_parent()
		if n == null:
			return false
		for c in n.get_children():
			if c.get_class() == kind:
				return true
	return false


## A window of the editor's own is closed as with its button: the one of this
## name, or without a name the one on top.
static func close(name: String) -> Dictionary:
	var found: Window = null
	for w in EditorInterface.get_base_control().find_children("*", "Window", true, false):
		var win := w as Window
		if win.visible and not win is Popup and not win.is_embedded() or win.visible and win is AcceptDialog:
			var title := _tidy(win.title).to_lower()
			var shown := _tidy(win.atr(win.title)).to_lower()
			var own := _tidy(str(win.name)).to_lower()
			if name == "" or title.begins_with(name) or shown.begins_with(name) or name.begins_with(title) and title != "" or name.replace(" ", "") in own:
				found = win
	if found == null:
		return {}
	var called := _tidy(found.atr(found.title))
	found.close_requested.emit()
	if found.visible:
		found.hide()
	return {"closed": called}


# --------------------------------------------------------------- under the mouse


## Where the mouse is, or was at `at`: [x, y] on the screen.
static func under(at: Array = []) -> Dictionary:
	var base := EditorInterface.get_base_control()
	var mouse := Vector2(at[0], at[1]) if at.size() == 2 else Vector2(DisplayServer.mouse_get_position())
	var all: Array = [base.get_window()]
	for w in base.find_children("*", "Window", true, false):
		if (w as Window).visible:
			all.append(w)
	all.reverse()
	for w in all:
		if not Rect2(Vector2(w.position), Vector2(w.size)).has_point(mouse) and at.is_empty():
			continue
		if w is PopupMenu and (w as PopupMenu).get_focused_item() >= 0:
			var p := w as PopupMenu
			var i := p.get_focused_item()
			return {"kind": "entry", "name": _tidy(p.get_item_text(i)), "shown": _tidy(p.atr(p.get_item_text(i))), "tip": _tidy(p.get_item_tooltip(i)), "keys": _keys(p.get_item_shortcut(i))}
		var here := mouse - Vector2(w.position)
		var c: Control = w.gui_get_hovered_control() if at.is_empty() else null
		if c == null and not w is PopupMenu:
			c = _at(w, here)
		if c != null:
			return _told_of(c, here)
	return {}


## The innermost part of the window that is at this place.
static func _at(n: Node, here: Vector2) -> Control:
	var all := n.get_children(true)
	all.reverse()
	for c in all:
		if c is Window or c is CanvasItem and not (c as CanvasItem).visible:
			continue
		var found := _at(c, here)
		if found != null:
			return found
		if c is Control and (c as Control).mouse_filter != Control.MOUSE_FILTER_IGNORE and (c as Control).get_global_rect().has_point(here):
			return c
	return null


static func _told_of(c: Control, here: Vector2) -> Dictionary:
	var out := {}
	var n: Node = c
	for k in 14:
		if n == null:
			break
		if out.is_empty():
			if n is EditorProperty and (n as EditorProperty).get_edited_object() != null:
				var e := n as EditorProperty
				out = {"kind": "property", "name": e.label, "shown": e.label, "class": e.get_edited_object().get_class(), "property": str(e.get_edited_property())}
			elif n is TabBar and (n as TabBar).tab_count > 0:
				var t := n as TabBar
				var i := t.get_tab_idx_at_point(here - t.get_global_position())
				if i >= 0:
					out = {"kind": "tab", "name": _tidy(t.get_tab_title(i)), "shown": _tidy(t.atr(t.get_tab_title(i)))}
			elif n is Tree:
				var item := (n as Tree).get_item_at_position(here - (n as Tree).get_global_position())
				if item != null:
					out = {"kind": "row", "name": item.get_text(0), "shown": item.get_text(0), "tip": _tidy(item.get_tooltip_text(0))}
			elif n is BaseButton:
				var b := n as BaseButton
				var text := _tidy((b as Button).text) if b is Button else ""
				var short := b.shortcut.resource_name if b.shortcut != null else ""
				if text != "" or short != "" or b.tooltip_text != "":
					out = {"kind": "button", "name": text if text != "" else short, "shown": _tidy(b.atr(text)), "tip": _tidy(b.tooltip_text), "keys": _keys(b.shortcut)}
		var over := n.get_parent()
		if over is TabContainer and n is Control and (over as TabContainer).get_tab_idx_from_control(n) >= 0:
			out["panel"] = _tidy((over as TabContainer).get_tab_title((over as TabContainer).get_tab_idx_from_control(n)))
			break
		n = over
	return out


# ------------------------------------------------------------- Godot's handbook


static func _read_the_book() -> void:
	if _sought:
		return
	_sought = true
	var v := Engine.get_version_info()
	var at := EditorInterface.get_editor_paths().get_cache_dir().path_join("editor_doc_cache-%d.%d.res" % [v["major"], v["minor"]])
	if not ResourceLoader.exists(at):
		return
	var book := ResourceLoader.load(at, "", ResourceLoader.CACHE_MODE_IGNORE)
	if book == null or not book.has_meta("classes"):
		return
	for c in book.get_meta("classes"):
		if c is Dictionary and c.has("name"):
			_book[c["name"]] = c


static func _plain(t: String) -> String:
	return t.to_lower().replace("_", "").replace(" ", "").replace("-", "").replace("/", "")


## What the handbook says of these words: a kind of node, a property of what is
## selected (or of any node), and the settings whose names have all of them.
static func doc(words: String) -> Dictionary:
	_read_the_book()
	var out := {"book": not _book.is_empty(), "class": {}, "property": {}, "settings": []}
	var want := _plain(words)
	for name in _book:
		if _plain(name) == want:
			out["class"] = {"name": name, "text": _book[name].get("brief_description", ""), "more": str(_book[name].get("description", "")).left(700)}
			break
	var lines: Array = []
	for n in EditorInterface.get_selection().get_selected_nodes():
		var c := n.get_class()
		while c != "":
			lines.append(c)
			c = ClassDB.get_parent_class(c)
	for c in ["CollisionObject2D", "CanvasItem", "Node2D", "Control", "Node3D", "Sprite2D", "Camera2D", "Label", "CharacterBody2D", "RigidBody2D", "Area2D", "Light3D", "AudioStreamPlayer", "Timer", "Node"]:
		lines.append(c)
	for c in lines:
		if out["property"].is_empty():
			for p in _book.get(c, {}).get("properties", []):
				if _plain(p["name"]) == want:
					out["property"] = {"class": c, "name": p["name"], "text": p.get("description", "")}
					break
	var parts := words.to_lower().split(" ", false)
	for where in ["ProjectSettings", "EditorSettings"]:
		for p in _book.get(where, {}).get("properties", []):
			var path: String = p["name"]
			if not "/" in path:
				continue
			var said := path.replace("_", " ").replace("/", " ")
			var all := parts.size() > 0
			for w in parts:
				all = all and said.contains(w)
			if all:
				out["settings"].append({"path": path, "editor": where == "EditorSettings", "text": str(p.get("description", "")).left(400)})
	return out


static func names() -> Array:
	_read_the_book()
	return _book.keys()
