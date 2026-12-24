extends Node2D
## Makes more enemies: copies of the first one in the scene.

@export var each := 2.0  # seconds
@export var most := 10  # at the same time
@export var copies_of := "enemy"  # the group of what it copies

var _model: Node2D


func _ready() -> void:
	await get_tree().process_frame
	var first := get_tree().get_first_node_in_group(copies_of) as Node2D
	if first == null:
		push_warning("There is no enemy to copy yet.")
		return
	_model = first.duplicate()
	var clock := Timer.new()
	clock.wait_time = each
	clock.timeout.connect(_more)
	add_child(clock)
	clock.start()


func _more() -> void:
	if get_tree().get_nodes_in_group(copies_of).size() >= most:
		return
	var one := _model.duplicate() as Node2D
	one.position = global_position + Vector2.from_angle(randf() * TAU) * 40
	get_parent().add_child(one)


func _exit_tree() -> void:
	if _model != null:
		_model.queue_free()
