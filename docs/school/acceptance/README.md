The tests of the client's list of 492 points, by number.

- `school/tests/acceptance/points.json`: the number of a point and the tests that prove it (`file::test`, or a page walk in `frontend/scripts/school`). Only points that are done stand there. Checked on 2 January 2027: 288.
- `school/tests/acceptance/test_points.py`: every named test exists, and no number stands twice. It does not run them; the whole suite does that.
- The tests were matched by what their names and files say, not each read line by line. Seven points (404, 407, 408, 409, 410, 412, 469) had only a walk through the pages until 2 January 2027; now each has a small test beside it (`frontend/src/school/kit/reach.test.ts`, `kit.test.ts`, `modules/box/box.test.ts`), which reads the code of every page and not the page on a screen: that is still the walk.
- The wording of the points, and what is still missing, lies in the private folder and never here: the repository is public.
