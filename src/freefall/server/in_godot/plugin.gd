@tool
extends EditorPlugin
## Apollo's helper: does in the editor what is said to Apollo.
## Requests come as a file in res://.godot/apollo, which only this PC writes.
## All that one request changes in a scene is one step for Ctrl+Z.

const HOME := "res://.godot/apollo/"
const Screen := preload("screen.gd")
var _stops := false
var _page := ""  # the last one Godot went to: 2D, 3D, Script, Game
var _busy := false
var _undone_in: Array[int] = []


func _enter_tree() -> void:
	main_screen_changed.connect(func(screen: String) -> void: _page = screen)
	DirAccess.make_dir_recursive_absolute(HOME)
	for old in ["ask.json", "answer.json"]:
		DirAccess.remove_absolute(HOME + old)
	_tell("here.json", {"pid": OS.get_process_id(), "made": FileAccess.get_md5((get_script() as Script).resource_path)})


func _exit_tree() -> void:
	DirAccess.remove_absolute(HOME + "here.json")


func _process(_delta: float) -> void:
	if _busy or not FileAccess.file_exists(HOME + "ask.json"):
		return
	_busy = true
	var asked: Variant = JSON.parse_string(FileAccess.get_file_as_string(HOME + "ask.json"))
	DirAccess.remove_absolute(HOME + "ask.json")
	if asked is Dictionary:
		var said: Variant = await _answer(asked)
		if said is Dictionary and said.has("error"):
			_tell("answer.json", {"id": asked.get("id"), "error": said["error"]})
		else:
			_tell("answer.json", {"id": asked.get("id"), "ok": said})
	_busy = false


func _tell(file: String, what: Dictionary) -> void:
	var f := FileAccess.open(HOME + file + ".new", FileAccess.WRITE)
	if f == null:
		return
	f.store_string(JSON.stringify(what))
	f.close()
	DirAccess.rename_absolute(HOME + file + ".new", HOME + file)


func _answer(asked: Dictionary) -> Variant:
	match asked.get("what"):
		"look":
			return look()
		"screen":
			return Screen.read()
		"press":
			return await Screen.press(asked)
		"setting":
			return await Screen.setting(asked)
		"under":
			return Screen.under(asked.get("at", []))
		"hide":
			hide_bottom_panel()
			return {}
		"close":
			return Screen.close(str(asked.get("name", "")))
		"doc":
			return Screen.doc(str(asked.get("words", "")))
		"classes":
			return Screen.names()
		"do":
			return await do(asked.get("ops", []), str(asked.get("title", "")))
		"undo":
			return undo(bool(asked.get("redo", false)))
		"pack":
			var copy := PackedScene.new()
			return {} if root() != null and copy.pack(root()) == OK and ResourceSaver.save(copy, HOME + "try.tscn") == OK else {"error": "I could not copy the scene"}
		"numbers":
			return _numbers(_find(asked.get("who"))) if _find(asked.get("who")) != null else {"error": "there is no such thing"}
		"check":
			return check(str(asked.get("code", "")))
		"log":
			var path := OS.get_user_data_dir().path_join("logs/godot.log")
			return {"log": _log(), "playing": EditorInterface.is_playing_scene(), "old": Time.get_unix_time_from_system() - FileAccess.get_modified_time(path) if FileAccess.file_exists(path) else 1e9}
	return {"error": "an unknown request"}


# ---------------------------------------------------------------- what is there


func root() -> Node:
	return EditorInterface.get_edited_scene_root()


func look() -> Dictionary:
	var top := root()
	var nodes: Array = []
	if top != null:
		_list(top, top, nodes)
	var chosen: Array = []
	for n in EditorInterface.get_selection().get_selected_nodes():
		if top != null and (n == top or top.is_ancestor_of(n)):
			chosen.append(str(top.get_path_to(n)))
	var scenes: Array = []
	var scripts: Array = []
	_files("res://", scenes, scripts, 0)
	var opened := EditorInterface.get_script_editor().get_current_script()
	return {
		"project": ProjectSettings.get_setting("application/config/name", ""), "folder": ProjectSettings.globalize_path("res://"), "version": Engine.get_version_info()["string"],
		"scene": top.scene_file_path if top != null else "", "open": EditorInterface.get_open_scenes(), "nodes": nodes, "selected": chosen, "playing": EditorInterface.is_playing_scene(),
		"main": ProjectSettings.get_setting("application/run/main_scene", ""), "scenes": scenes, "scripts": scripts, "script": opened.resource_path if opened != null else "",
		"page": _page,
		"view": [ProjectSettings.get_setting("display/window/size/viewport_width", 1152), ProjectSettings.get_setting("display/window/size/viewport_height", 648)],
	}


func _list(n: Node, top: Node, rows: Array) -> void:
	if rows.size() > 400:
		return
	var row := {"path": str(top.get_path_to(n)), "name": str(n.name), "type": n.get_class(), "parent": "" if n == top else str(top.get_path_to(n.get_parent())), "script": n.get_script().resource_path if n.get_script() != null else ""}
	if n is Node2D:
		row["at"] = [n.position.x, n.position.y]
		var box := _box2(n)
		if box.has_area():
			row["size"] = [box.size.x, box.size.y]
	elif n is Control:
		row["at"] = [n.position.x, n.position.y]
		row["size"] = [n.size.x, n.size.y]
	elif n is Node3D:
		row["at"] = [n.position.x, n.position.y, n.position.z]
		var box3 := _box3(n)
		if box3.has_volume():
			row["size"] = [box3.size.x, box3.size.y, box3.size.z]
	var groups := n.get_groups().map(func(g): return str(g)).filter(func(g): return not g.begins_with("_"))
	if not groups.is_empty():
		row["groups"] = groups
	if n is Sprite2D and n.texture != null:
		row["pic"] = n.texture.resource_path
	if "text" in n:
		row["text"] = str(n.get("text")).left(60)
	if "visible" in n and not n.get("visible"):
		row["hidden"] = true
	if n != top and n.scene_file_path != "":
		row["scene"] = n.scene_file_path
	rows.append(row)
	if n == top or n.scene_file_path == "":  # not inside a scene that is used here
		for c in n.get_children():
			_list(c, top, rows)


func _files(folder: String, scenes: Array, scripts: Array, deep: int) -> void:
	if deep > 6 or folder.begins_with("res://addons"):
		return
	for f in DirAccess.get_files_at(folder):
		if f.get_extension() == "tscn" and scenes.size() < 200:
			scenes.append(folder.path_join(f))
		elif f.get_extension() == "gd" and scripts.size() < 200:
			scripts.append(folder.path_join(f))
	for d in DirAccess.get_directories_at(folder):
		if not d.begins_with("."):
			_files(folder.path_join(d), scenes, scripts, deep + 1)


## What it covers, in the coordinates of the scene.
func _box2(n: Node) -> Rect2:
	var all := Rect2()
	var own := Rect2()
	if n is Sprite2D and n.texture != null:
		own = n.get_rect()
	elif n is CollisionShape2D and n.shape != null:
		own = n.shape.get_rect()
	elif n is Polygon2D and n.polygon.size() > 0:
		own = Rect2(n.polygon[0], Vector2.ZERO)
		for p in n.polygon:
			own = own.expand(p)
	elif n is Control and not (n.get_parent() is CanvasLayer):
		own = Rect2(Vector2.ZERO, n.size)
	if own.has_area():
		all = _up(n) * own
	for c in n.get_children():
		if c is CanvasLayer:
			continue
		var box := _box2(c)
		if box.has_area():
			all = all.merge(box) if all.has_area() else box
	return all


## Where a node stands, also one that is not in the scene yet.
func _up(n: Node) -> Transform2D:
	var t := Transform2D.IDENTITY
	while n is CanvasItem:
		t = (n as CanvasItem).get_transform() * t
		n = n.get_parent()
	return t


func _box3(n: Node) -> AABB:
	var all := AABB()
	if n is VisualInstance3D and not (n is Light3D):
		all = _up3(n) * n.get_aabb()
	for c in n.get_children():
		var box := _box3(c)
		if box.has_volume():
			all = all.merge(box) if all.has_volume() else box
	return all


func _up3(n: Node) -> Transform3D:
	var t := Transform3D.IDENTITY
	while n is Node3D:
		t = (n as Node3D).transform * t
		n = n.get_parent()
	return t


func _log() -> String:
	var path := OS.get_user_data_dir().path_join("logs/godot.log")
	return FileAccess.get_file_as_string(path).right(6000) if FileAccess.file_exists(path) else ""


# --------------------------------------------------------------------- doing it


func do(ops: Array, title: String) -> Dictionary:
	var made: Array = []
	var done: Array = []
	for op in ops:
		var said: Variant = await _one(op, title, made)
		if said is Dictionary and said.has("error"):
			return {"error": said["error"], "new": made, "done": done}
		done.append(said if said is Dictionary else {})
	if ops.any(func(o): return o.get("do") in ["tree", "set", "delete", "copy", "place", "under", "scene", "stop"]):
		_show_the_scene()
	return {"new": made, "done": done}


## After a game Godot stays on its empty "Game" page, and nothing that is
## changed can be seen there: back to the scene. Never away from a script.
func _show_the_scene() -> void:
	if root() == null or EditorInterface.is_playing_scene() and not _stops:
		return
	if _page == "Game":
		EditorInterface.set_main_screen_editor("3D" if root() is Node3D else "2D")
	_stops = false


func _find(who: Variant) -> Node:
	var top := root()
	if top == null:
		return null
	if str(who) in ["", "."]:
		return top
	return top.get_node_or_null(NodePath(str(who)))


func _action(title: String) -> EditorUndoRedoManager:
	var steps := get_undo_redo()
	steps.create_action("Apollo " + title.left(60), UndoRedo.MERGE_DISABLE, root())
	return steps


func _one(op: Dictionary, title: String, made: Array) -> Variant:
	match op.get("do"):
		"files":
			return await _write(op.get("files", {}))
		"over":
			return _over(op, title)
		"scene":
			return await _new_scene(op)
		"open":
			EditorInterface.open_scene_from_path(op["path"])
			return {}
		"tree":
			return await _add(op, title, made)
		"set":
			return _set_all(op, title)
		"place":
			return _put_beside(op, title)
		"delete", "rename", "under", "copy", "order":
			return _change(op, title, made)
		"script":
			return _attach(op, title)
		"select":
			var some := EditorInterface.get_selection()
			some.clear()
			for who in op["who"]:
				if _find(who) != null:
					some.add_node(_find(who))
					EditorInterface.edit_node(_find(who))
			return {}
		"screen":
			var page: String = op["to"]
			if page == "AssetLib":  # its older name
				for tab in Screen.read()["tabs"]:
					if tab["name"] == "Asset Store":
						page = tab["name"]
			EditorInterface.set_main_screen_editor(page)
			return {}
		"edit":
			var code := load(op["path"]) as Script
			if code == null:
				return {"error": "there is no such script"}
			EditorInterface.edit_script(code, int(op.get("line", -1)), 0)
			EditorInterface.set_main_screen_editor("Script")
			return {}
		"save":
			return _save(str(op.get("path", "")))
		"run":
			return _run(str(op.get("scene", "")))
		"stop":
			EditorInterface.stop_playing_scene()
			_stops = true
			return {}
		"setting":
			if not op.has("only") or str(ProjectSettings.get_setting(op["name"], "")) == op["only"]:
				ProjectSettings.set_setting(op["name"], _value(op["value"]))
				ProjectSettings.save()
			return {}
		"connect":
			return _connect(op, title)
		"group":
			var member := _find(op["who"])
			if member == null:
				return {"error": "there is no " + str(op["who"])}
			var steps := _action(title)
			steps.add_do_method(member, "add_to_group", op["name"], true)
			steps.add_undo_method(member, "remove_from_group", op["name"])
			steps.commit_action()
			return {}
	return {"error": "an unknown step"}


## A new text for a script that is there; Ctrl+Z brings the old one back.
func _over(op: Dictionary, title: String) -> Dictionary:
	var old := FileAccess.get_file_as_string(op["path"])
	var steps := _action(title)
	steps.add_do_method(self, "_rewrite", op["path"], op["text"])
	steps.add_undo_method(self, "_rewrite", op["path"], old)
	steps.commit_action()
	return {}


func _rewrite(path: String, text: String) -> void:
	var out := FileAccess.open(path, FileAccess.WRITE)
	if out == null:
		return
	out.store_string(text)
	out.close()
	var code := load(path) as GDScript
	if code != null:
		code.source_code = text
		code.reload(true)
	EditorInterface.get_resource_filesystem().update_file(path)
	var windows := EditorInterface.get_script_editor().get_open_script_editors()
	var scripts := EditorInterface.get_script_editor().get_open_scripts()
	for i in mini(windows.size(), scripts.size()):
		if scripts[i].resource_path == path and windows[i].get_base_editor() is CodeEdit:
			(windows[i].get_base_editor() as CodeEdit).text = text


func _write(files: Dictionary) -> Dictionary:
	var names := {}
	var pictures := PackedStringArray()
	for f in files:
		var path := "res://" + str(f)
		var text := str(files[f])
		var n := 2
		while FileAccess.file_exists(path) and FileAccess.get_file_as_string(path) != text:  # never over a file of the user
			path = "res://%s%d.%s" % [str(f).get_basename(), n, str(f).get_extension()]
			n += 1
		names[f] = path
		if FileAccess.file_exists(path):
			continue
		DirAccess.make_dir_recursive_absolute(path.get_base_dir())
		var out := FileAccess.open(path, FileAccess.WRITE)
		if out == null:
			return {"error": "I could not write " + path}
		out.store_string(text)
		out.close()
		EditorInterface.get_resource_filesystem().update_file(path)
		if path.get_extension() in ["svg", "png"]:
			pictures.append(path)
	if not pictures.is_empty():
		EditorInterface.get_resource_filesystem().reimport_files(pictures)
		for i in 100:
			if Array(pictures).all(func(p): return ResourceLoader.exists(p)):
				break
			await get_tree().process_frame
	return {"names": names}


## "Vector2(1, 2)", "res://x.svg", {"new": "BoxMesh", "size": "Vector3(1, 1, 1)"}
func _value(v: Variant) -> Variant:
	if v is Dictionary and v.has("new"):
		if not ClassDB.can_instantiate(v["new"]) or not ClassDB.is_parent_class(v["new"], "Resource"):
			return null
		var made: Resource = ClassDB.instantiate(v["new"])
		for k in v:
			if k != "new":
				made.set(k, _value(v[k]))
		return made
	if v is String and v.begins_with("res://"):
		return load(v)
	if v is String and v.begins_with("="):  # plain text, whatever it looks like
		return v.substr(1)
	if v is String:
		var got: Variant = str_to_var(v)
		return v if got == null else got
	return v


func _make(t: Dictionary) -> Node:
	var n: Node = null
	if t.has("scene"):
		var packed := load(t["scene"]) as PackedScene
		n = packed.instantiate(PackedScene.GEN_EDIT_STATE_INSTANCE) if packed != null else null
	elif ClassDB.can_instantiate(t["type"]) and ClassDB.is_parent_class(t["type"], "Node"):
		n = ClassDB.instantiate(t["type"])
	if n == null:
		return null
	n.name = t["name"]
	if t.get("script", "") != "":
		n.set_script(load(t["script"]))
	for k in t.get("props", {}):
		_put(n, k, _value(t["props"][k]))
	for g in t.get("groups", []):
		n.add_to_group(g, true)
	for c in t.get("nodes", []):
		var child := _make(c)
		if child == null:
			n.free()
			return null
		n.add_child(child)
	return n


## A property of a node; "a:b" is one of the thing it holds, "theme/x" its own.
func _put(n: Object, k: String, v: Variant) -> void:
	if ":" in k:
		n.set_indexed(k, v)
	elif n is Control and k in ["anchors_preset", "layout"]:
		(n as Control).set_anchors_and_offsets_preset(int(v))
	else:
		n.set(k, v)


func _own(n: Node, top: Node) -> void:
	if n != top:
		n.owner = top
	if n == top or n.scene_file_path == "":
		for c in n.get_children():
			_own(c, top)


func _new_scene(op: Dictionary) -> Dictionary:
	var top := _make(op["tree"])
	if top == null:
		return {"error": "Godot has no %s" % op["tree"].get("type", "such thing")}
	for c in top.get_children():
		_own(c, top)
	var path := str(op["path"])
	var n := 2
	while FileAccess.file_exists(path):
		path = str(op["path"]).get_basename() + str(n) + ".tscn"
		n += 1
	var packed := PackedScene.new()
	packed.pack(top)
	top.free()
	if ResourceSaver.save(packed, path) != OK:
		return {"error": "I could not save " + path}
	EditorInterface.get_resource_filesystem().update_file(path)
	EditorInterface.open_scene_from_path(path)
	for i in 120:
		await get_tree().process_frame
		if root() != null and root().scene_file_path == path:
			break
	if root() is Node3D or root() is CanvasItem:
		EditorInterface.set_main_screen_editor("3D" if root() is Node3D else "2D")
	return {"path": path}


func _add(op: Dictionary, title: String, made: Array) -> Dictionary:
	var top := root()
	if top == null:
		return {"error": "no scene is open"}
	var parent := _find(op.get("under", "."))
	if parent == null:
		return {"error": "there is no " + str(op.get("under"))}
	var n := _make(op["tree"])
	if n == null:
		return {"error": "Godot has no %s" % op["tree"].get("type", "such thing")}
	if op.has("at"):
		_put(n, "position", _point(n, op["at"]))
	elif not op.get("still", false):
		_place(n, parent, op)
	var steps := _action(title)
	steps.add_do_method(parent, "add_child", n, true)
	if op.has("order"):
		steps.add_do_method(parent, "move_child", n, int(op["order"]))
	steps.add_do_method(self, "_own", n, top)
	steps.add_do_reference(n)
	steps.add_undo_method(parent, "remove_child", n)
	steps.commit_action()
	made.append(str(top.get_path_to(n)))
	var some := EditorInterface.get_selection()
	some.clear()
	some.add_node(n)
	EditorInterface.edit_node(n)
	return {"path": str(top.get_path_to(n)), "name": str(n.name)}


func _point(n: Node, at: Array) -> Variant:
	if n is Node3D:
		return Vector3(at[0], at[1], at[2] if at.size() > 2 else 0.0)
	return Vector2(at[0], at[1])


## Where there is room: next to `beside`, else in the middle of the picture and
## from there to the right, never on top of what stands there.
func _place(n: Node, parent: Node, op: Dictionary) -> void:
	var top := root()
	if n is Node2D and (parent == top or op.has("beside")):
		var view := Vector2(ProjectSettings.get_setting("display/window/size/viewport_width", 1152), ProjectSettings.get_setting("display/window/size/viewport_height", 648))
		var box := _box2(n)
		if not box.has_area():
			box = Rect2(-20, -20, 40, 40)
		var others: Array[Rect2] = []
		for c in top.get_children():
			if c is Node2D and c != n and _box2(c).has_area() and not c.is_in_group("background"):
				others.append(_box2(c))
		var at := view / 2
		var step := Vector2(box.size.x + 16, 0)
		if op.has("beside") and _find(op["beside"]) != null:
			var other := _box2(_find(op["beside"]))
			if not other.has_area():
				other = Rect2(_up(_find(op["beside"])).origin - Vector2(20, 20), Vector2(40, 40))
			var room := (other.size + box.size) / 2 + Vector2(16, 16)
			match op.get("side", "right"):
				"left":
					at = other.get_center() - Vector2(room.x, 0)
					step = -step
				"above", "on":
					at = Vector2(other.get_center().x, other.position.y - box.size.y / 2 - (0.0 if op.get("side") == "on" else 16.0))
				"below":
					at = other.get_center() + Vector2(0, room.y)
				"in":
					at = other.get_center()
					others.clear()
				_:
					at = other.get_center() + Vector2(room.x, 0)
		at -= box.get_center()
		for i in 40:
			var here := Rect2(box.position + at, box.size).grow(-1)
			if not others.any(func(o): return o.intersects(here)):
				break
			at += step
		n.position = (parent as Node2D).global_transform.affine_inverse() * at if parent is Node2D else at
	elif n is Node3D and (parent == top or op.has("beside")):
		var box3 := _box3(n)
		var others3: Array[AABB] = []
		for c in top.get_children():
			if c is Node3D and c != n and _box3(c).has_volume() and not c.is_in_group("background"):
				others3.append(_box3(c))
		var at3: Vector3 = n.position
		var step3 := Vector3(box3.size.x + 0.3, 0, 0)
		if op.has("beside") and _find(op["beside"]) is Node3D:
			var other3 := _box3(_find(op["beside"]))
			var mid := other3.get_center()
			var room3 := (other3.size + box3.size) / 2 + Vector3.ONE * 0.3
			match op.get("side", "right"):
				"left":
					at3 = Vector3(mid.x - room3.x, at3.y, mid.z)
					step3 = -step3
				"above", "on":
					at3 = Vector3(mid.x, other3.end.y - box3.position.y + n.position.y, mid.z)
				"front":
					at3 = Vector3(mid.x, at3.y, mid.z + room3.z)
				"behind":
					at3 = Vector3(mid.x, at3.y, mid.z - room3.z)
				_:
					at3 = Vector3(mid.x + room3.x, at3.y, mid.z)
		for i in 40:
			var here3 := AABB(box3.position - n.position + at3, box3.size).grow(-minf(0.05, box3.get_shortest_axis_size() / 3))
			if not box3.has_volume() or not others3.any(func(o): return o.intersects(here3)):
				break
			at3 += step3
		n.position = at3


## Something that is there already goes next to something else.
func _put_beside(op: Dictionary, title: String) -> Dictionary:
	var n := _find(op["who"][0])
	if n == null or not (n is Node2D or n is Node3D) or _find(op["beside"]) == null:
		return {"error": "that has no place in the scene"}
	var old: Variant = n.get("position")
	n.set("position", Vector2.ZERO if n is Node2D else Vector3(0, n.position.y, 0))
	_place(n, n.get_parent(), op)
	var new: Variant = n.get("position")
	n.set("position", old)
	var steps := _action(title)
	steps.add_do_property(n, "position", new)
	steps.add_undo_property(n, "position", old)
	steps.commit_action()
	return {"now": {"position": var_to_str(new)}}


## The numbers that a script lets one change, and what the node itself has.
func _numbers(n: Node) -> Dictionary:
	var out := {}
	for p in n.get_property_list():
		if p["usage"] & PROPERTY_USAGE_EDITOR and p["type"] in [TYPE_INT, TYPE_FLOAT, TYPE_BOOL, TYPE_VECTOR2, TYPE_VECTOR3, TYPE_COLOR, TYPE_STRING] and out.size() < 150:
			out[p["name"]] = var_to_str(n.get(p["name"]))
	return out


func _set_all(op: Dictionary, title: String) -> Dictionary:
	var before := {}
	for who in op["who"]:
		if _find(who) == null:
			return {"error": "there is no " + str(who)}
	var steps := _action(title)
	for who in op["who"]:
		var n := _find(who)
		for k in op.get("props", {}):
			var old: Variant = n.get_indexed(k)
			var new: Variant = _value(op["props"][k])
			if op.get("add", false):
				new = old + new
			elif op.get("times", false):
				new = old * new
			before[k] = var_to_str(new)
			steps.add_do_method(self, "_put", n, k, new)
			steps.add_undo_method(self, "_put", n, k, old)
	steps.commit_action()
	return {"now": before}


func _change(op: Dictionary, title: String, made: Array) -> Dictionary:
	var top := root()
	var some: Array[Node] = []
	for who in op["who"]:
		var n := _find(who)
		if n == null:
			return {"error": "there is no " + str(who)}
		if n == top and op["do"] in ["delete", "under", "copy", "order"]:
			return {"error": "that is the whole scene"}
		some.append(n)
	var steps := _action(title)
	for n in some:
		var parent := n.get_parent()
		match op["do"]:
			"delete":
				steps.add_do_method(parent, "remove_child", n)
				steps.add_undo_method(parent, "add_child", n, true)
				steps.add_undo_method(parent, "move_child", n, n.get_index())
				steps.add_undo_method(self, "_own", n, top)
				steps.add_undo_reference(n)
			"rename":
				steps.add_do_property(n, "name", op["name"])
				steps.add_undo_property(n, "name", str(n.name))
			"order":
				steps.add_do_method(parent, "move_child", n, int(op["to"]))
				steps.add_undo_method(parent, "move_child", n, n.get_index())
			"under":
				var to := _find(op["to"])
				if to == null or to == n or n.is_ancestor_of(to):
					steps.commit_action(false)
					return {"error": "it cannot go there"}
				steps.add_do_method(n, "reparent", to, true)
				steps.add_do_method(self, "_own", n, top)
				steps.add_undo_method(n, "reparent", parent, true)
				steps.add_undo_method(parent, "move_child", n, n.get_index())
				steps.add_undo_method(self, "_own", n, top)
			"copy":
				for i in int(op.get("count", 1)):
					var twin := n.duplicate()
					twin.name = str(n.name)
					if twin is Node2D:
						var wide := _box2(n).size.x
						twin.position = n.position + Vector2((wide if wide > 0 else 40.0) + 16, 0) * (i + 1)
					elif twin is Node3D:
						twin.position = n.position + Vector3(_box3(n).size.x + 0.3, 0, 0) * (i + 1)
					steps.add_do_method(parent, "add_child", twin, true)
					steps.add_do_method(self, "_own", twin, top)
					steps.add_do_reference(twin)
					steps.add_undo_method(parent, "remove_child", twin)
					made.append(twin)
	steps.commit_action()
	for i in made.size():
		if made[i] is Node:
			made[i] = str(top.get_path_to(made[i]))
	return {}


func _attach(op: Dictionary, title: String) -> Dictionary:
	var n := _find(op["who"])
	if n == null:
		return {"error": "there is no " + str(op["who"])}
	var code: Script = ResourceLoader.load(op["path"], "", ResourceLoader.CACHE_MODE_REPLACE) if op.get("path", "") != "" else null
	var steps := _action(title)
	steps.add_do_method(n, "set_script", code)
	steps.add_undo_method(n, "set_script", n.get_script())
	steps.commit_action()
	return {}


func _connect(op: Dictionary, title: String) -> Dictionary:
	var from := _find(op["who"])
	var to := _find(op["to"])
	if from == null or to == null or not from.has_signal(op["signal"]):
		return {"error": "there is no such signal"}
	var steps := _action(title)
	steps.add_do_method(from, "connect", op["signal"], Callable(to, op["call"]), CONNECT_PERSIST)
	steps.add_undo_method(from, "disconnect", op["signal"], Callable(to, op["call"]))
	steps.commit_action()
	return {}


func _save(path: String) -> Dictionary:
	if root() == null:
		return {"error": "no scene is open"}
	if path != "":
		EditorInterface.save_scene_as(path)
	elif root().scene_file_path == "":
		path = "res://" + str(root().name).to_snake_case() + ".tscn"
		EditorInterface.save_scene_as(path)
	elif EditorInterface.save_scene() != OK:
		return {"error": "Godot could not save"}
	return {"path": root().scene_file_path if root().scene_file_path != "" else path}


func _run(scene: String) -> Dictionary:
	if EditorInterface.is_playing_scene():
		EditorInterface.stop_playing_scene()
	if scene == "current":
		if root() == null:
			return {"error": "no scene is open"}
		if root().scene_file_path == "":
			_save("")
		EditorInterface.play_current_scene()
	elif scene != "":
		EditorInterface.play_custom_scene(scene)
	else:
		var main := str(ProjectSettings.get_setting("application/run/main_scene", ""))
		if main == "" or not ResourceLoader.exists(main):
			if root() == null:
				return {"error": "there is no scene to run"}
			ProjectSettings.set_setting("application/run/main_scene", _save("")["path"])
			ProjectSettings.save()
		EditorInterface.play_main_scene()
	return {}


func undo(redo: bool) -> Dictionary:
	if root() == null:
		return {"error": "no scene is open"}
	var steps := get_undo_redo()
	var own := steps.get_history_undo_redo(steps.get_object_history_id(root()))
	if redo and not own.has_redo() or not redo and not own.has_undo():
		return {"error": "there is nothing to take back"}
	if redo:
		own.redo()
	var name := own.get_current_action_name()  # all steps of one request have its name
	if redo:
		while own.has_redo() and own.get_action_name(own.get_current_action() + 1) == name and name.begins_with("Apollo"):
			own.redo()
	else:
		own.undo()
		while own.has_undo() and own.get_current_action_name() == name and name.begins_with("Apollo"):
			own.undo()
	return {"what": name}


class Listener:
	extends Logger
	var heard: Array = []

	func _log_error(_function: String, _file: String, line: int, code: String, rationale: String, _notify: bool, _type: int, _backtraces: Array[ScriptBacktrace]) -> void:
		heard.append({"line": line, "text": rationale if rationale != "" else code})


## The mistakes in a script, before anything uses it.
func check(code: String) -> Dictionary:
	var ear := Listener.new()
	OS.add_logger(ear)
	var script := GDScript.new()
	script.source_code = code
	var ok := script.reload()
	OS.remove_logger(ear)
	return {"good": ok == OK, "wrong": ear.heard.slice(0, 6)}
