extends Area2D
## Who walks into what this is under comes to the next level.

@export_file("*.tscn") var next_scene := ""


func _ready() -> void:
	var of := get_parent()
	if "needs_key" in of:  # a door that has to be opened first: it is gone when it opens
		of.tree_exiting.connect(func(): if of.is_queued_for_deletion(): _go(of.get_tree()))
		return
	body_entered.connect(func(body: Node): if body.is_in_group("player"): _go(get_tree()))


func _go(tree: SceneTree) -> void:
	if next_scene != "" and tree != null:
		tree.change_scene_to_file.call_deferred(next_scene)
