-- Module 21, review round 1: what a maths teacher has seen. `seen`: the sentences of every version he said yes to. A sentence of a later change
-- that is neither among them nor in the book needs his look again before the lesson can be approved (checks.py, check "words").
alter table lessons.made add column seen jsonb not null default '[]';
alter table lessons.review add column version int;
