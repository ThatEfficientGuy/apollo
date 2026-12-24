extends Node
## Under a thing: who touches it loses a life. Without lives the game starts again.

@export var harm := 1
@export var pause := 1.0  # seconds until it can hurt again

var _ready_at := 0


func _ready() -> void:
	var me := get_parent()
	if me.has_node("Touch"):
		me = me.get_node("Touch")
	if not me.has_signal("body_entered"):
		me = _area(me)
	me.body_entered.connect(_touched)


func _touched(body: Node) -> void:
	if not body.is_in_group("player") or Time.get_ticks_msec() < _ready_at:
		return
	_ready_at = Time.get_ticks_msec() + int(pause * 1000)
	if get_tree().has_group("health"):
		get_tree().call_group("health", "lose", harm)
	else:
		get_tree().reload_current_scene.call_deferred()


func _area(of: Node) -> Area2D:
	"""A wall does not tell who touches it: an area of its shape, a little bigger, does."""
	var area := Area2D.new()
	for c in of.get_children():
		if c is CollisionShape2D or c is CollisionPolygon2D:
			var same := c.duplicate() as Node2D
			same.scale *= 1.08
			area.add_child(same)
	of.add_child.call_deferred(area)
	return area
