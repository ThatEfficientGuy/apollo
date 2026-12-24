extends Node
## Under a coin or an enemy: when it is gone, a new one comes after a while.

@export var seconds := 5.0


func _ready() -> void:
	var me := get_parent()
	var copy := me.duplicate()
	var place := me.get_parent()
	me.tree_exited.connect(func() -> void:
		if not is_instance_valid(place) or not place.is_inside_tree():
			copy.queue_free()
			return
		await place.get_tree().create_timer(seconds).timeout
		if is_instance_valid(place):
			place.add_child(copy))
