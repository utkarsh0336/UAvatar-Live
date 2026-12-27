-- How long the rows of module 9 stay (data map of module 14): these three may only grow, so the clean-up of a school takes them in the role school_cleaner,
-- never before the shortest time of the map: answers 365 days, the line and the rounds 30 days. The office chooses the number of days on /safety/keep.
select safety.may_clean('box.answer', 'came_at', 365), safety.may_clean('box.round', 'at', 30), safety.may_clean('box.line', 'came_at', 30);
