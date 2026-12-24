extends Node
## Under spikes, water or an enemy: who touches it goes back to where the game began.

var _starts := {}


func _ready() -> void:
	for player in get_tree().get_nodes_in_group("player"):
		_starts[player] = player.global_position
	var me := get_parent()
	if me.has_node("Touch"):
		me = me.get_node("Touch")
	if not me.has_signal("body_entered"):
		me = _area(me)
	me.body_entered.connect(_touched)


func _touched(body: Node) -> void:
	if body in _starts:
		_back.call_deferred(body)


func _back(body: Node) -> void:
	if not is_instance_valid(body):
		return
	body.global_position = _starts[body]
	if "velocity" in body:
		body.velocity *= 0.0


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
