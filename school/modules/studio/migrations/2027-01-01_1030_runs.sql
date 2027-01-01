-- The yes of UAvatar's admin starts the real training (module 1), inside a limit in rupees that the admin types for this one avatar. `practice`: the same way tried for free,
-- with stand-ins. An approval is open from began_at until ended_at: the maker said that the avatar is good, or the admin or the maker ended it. Nothing rented works outside one.
alter table studio.request drop constraint request_place_check;
alter table studio.request add constraint request_place_check check (place in ('practice', 'amd', 'modal', 'runpod')),
  add column limit_inr int check (limit_inr between 1 and 1000000), add column began_at timestamptz, add column ended_at timestamptz,
  add check (limit_inr is null or state <> 'waiting');
create unique index on studio.request (studio_id) where state = 'yes' and limit_inr is not null and ended_at is null;

alter table studio.ours_request drop constraint ours_request_place_check;
alter table studio.ours_request add constraint ours_request_place_check check (place in ('practice', 'amd', 'modal', 'runpod')),
  add column limit_inr int check (limit_inr between 1 and 1000000), add column began_at timestamptz, add column ended_at timestamptz,
  add check (limit_inr is null or state <> 'waiting');
create unique index on studio.ours_request (studio_id) where state = 'yes' and limit_inr is not null and ended_at is null;
