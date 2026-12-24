extends Area2D
## Picked up: the player is faster for a while.

@export var times := 1.6
@export var seconds := 5.0


func _ready() -> void:
	body_entered.connect(_touched)


func _touched(body: Node) -> void:
	if not body.is_in_group("player") or not "speed" in body:
		return
	set_deferred("monitoring", false)
	hide()
	body.speed *= times
	await get_tree().create_timer(seconds).timeout
	if is_instance_valid(body):
		body.speed /= times
	queue_free()
