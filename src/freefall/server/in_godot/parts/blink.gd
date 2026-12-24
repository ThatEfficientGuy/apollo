extends Node
## Under the player: it blinks when a life is lost.

@export var times := 4

var _lives := -1


func _process(_delta: float) -> void:
	var count := 0
	for l in get_tree().get_nodes_in_group("health"):
		if "lives" in l:
			count += l.lives
	if _lives >= 0 and count < _lives:
		var fade := create_tween().set_loops(times)
		fade.tween_property(get_parent(), "modulate:a", 0.2, 0.08)
		fade.tween_property(get_parent(), "modulate:a", 1.0, 0.08)
	_lives = count
