extends CharacterBody2D
## Walks to and fro on a platform. Jump on it and it is gone.

@export var speed := 90.0
@export var gravity := 1300.0
@export var far := 220.0  # it stays this near to where it starts

var _way := -1.0
var _start := 0.0


func _ready() -> void:
	_start = global_position.x
	$Touch.body_entered.connect(_on_touch)


func _physics_process(delta: float) -> void:
	velocity.y += gravity * delta
	velocity.x = _way * speed
	move_and_slide()
	var away := (global_position.x - _start) * _way > far
	if away or is_on_wall() or (is_on_floor() and not _ground_ahead()):
		_way = -_way
	if has_node("Picture"):
		$Picture.flip_h = _way > 0


func _ground_ahead() -> bool:
	var from := global_position + Vector2(_way * 32, 0)
	var ray := PhysicsRayQueryParameters2D.create(from, from + Vector2(0, 60), 1, [get_rid()])
	return not get_world_2d().direct_space_state.intersect_ray(ray).is_empty()


func _on_touch(body: Node) -> void:
	if not body.is_in_group("player"):
		return
	if body.global_position.y < global_position.y - 20:  # from above
		body.velocity.y = -400
		get_tree().call_group("score", "add", 1)
		queue_free()
	elif get_tree().has_group("health"):
		get_tree().call_group("health", "lose", 1)
	else:
		get_tree().reload_current_scene.call_deferred()
