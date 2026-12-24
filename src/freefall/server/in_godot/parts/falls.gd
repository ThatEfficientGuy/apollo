extends Node2D
## Makes copies of the first coin (or another group) that fall from above.

@export var each := 1.0  # seconds
@export var copies_of := "coin"
@export var speed := 160.0
@export var area := Vector2(1152, 648)

var _model: Node2D
var _time := 0.0
var _falling: Array[Node2D] = []


func _process(delta: float) -> void:
	if _model == null:
		var first := get_tree().get_first_node_in_group(copies_of) as Node2D
		if first == null:
			return
		_model = first.duplicate()
	_time -= delta
	if _time <= 0:
		_time = each
		var one := _model.duplicate() as Node2D
		one.position = Vector2(randf_range(40, area.x - 40), -40)
		get_parent().add_child(one)
		_falling.append(one)
	for one in _falling.duplicate():
		if not is_instance_valid(one):
			_falling.erase(one)
			continue
		one.position.y += speed * delta
		if one.position.y > area.y + 60:
			_falling.erase(one)
			one.queue_free()


func _exit_tree() -> void:
	if _model != null:
		_model.queue_free()
