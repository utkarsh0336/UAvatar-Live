"""What the caller's words do to the face: python -X utf8 -m unittest tests.test_mood"""
import unittest

from uav_backend.mood import mood

GLAD = """Thank you very much.
Thanks a lot, that helps me.
Okay, thank you.
No problem, thank you.
Hello.
Hi Nancy!
Hello, what do you make?
Good morning.
Good evening, Jarvis.
Namaste.
Goodbye.
Okay, bye.
Have a nice day.
Very good.
That's great.
Wow, that is really impressive.
You are very helpful.
You're so funny.
Good job.
Well done.
I love your voice.
I really like it.
I am so happy today.
I'm glad to hear it.
Good news, we got the order.
We just won the match!
It is my birthday today.
I got the job!
My daughter got married, I am very proud.
My sister had a baby, I'm so happy.
Can you tell me a joke?
I am only joking.
Ha ha ha.
Nice to meet you.
I appreciate your help.
Perfect.
Sounds good.
No pain at all, thank you.""".split("\n")
SERIOUS = """I have a problem.
We had a problem last week. A glove was torn, and one of our nurses is really upset.
The last delivery was late again.
And nobody called me back.
The software keeps crashing.
A nurse pricked herself with the needle.
The needle broke.
We have a big problem with the last order.
There is an issue with your syringes.
The needle is broken.
The box arrived damaged.
Two of the bags are leaking.
It does not work.
The app is not working.
The software stopped working yesterday.
I want to make a complaint.
I am very disappointed.
This is unacceptable.
Your service is really bad.
That was a waste of time.
I am not happy with it.
I don't like this answer.
Nobody answers my calls.
We got the wrong order.
The order has not arrived.
My father is ill.
My mother is in the hospital.
My father has cancer, which syringe does he need?
My son had an accident.
My dog died yesterday.
Our patient is bleeding.
My grandmother needs surgery next week.
I feel very sad today.
I am so tired and worried.
I have a fever.
I'm not feeling well.
I lost my job.
She passed away last month.
It is an emergency.
My baby swallowed the cap.
I want to kill myself.
Unfortunately, the last one was expired.
Thank you, but it is broken.
Great, it is broken again.
Hello, I have a problem with the catheter.
Something went wrong with my payment.
Good morning. My wife is very ill.
It's not funny.""".split("\n")
NEUTRAL = """No problem.
Is the pain less with the safety cannula?
What happens if the needle breaks?
How do you handle complaints?
Is it too late to call the office?
How is the order packed?
Can the needle be cut?
No problem at all.
Do you have a pain relief patch?
Is it painless?
Is it without pain?
Do you sell wound dressings?
Is it for infection control?
What is the shelf life of the insulin syringe?
Which problem does it solve?
Does it prevent infections?
Does UCXO have a complaints module?
How do I apply for sick leave in it?
Can the software issue an invoice?
Can it issue the certificate?
Whom do I call if there is a problem?
What happens if it is broken?
Can I return it in case it is damaged?
Is it good for children?
Which one is good?
Is the quality good?
No, thank you.
No thanks.
I am not sick, I only ask.
Don't worry.
I want a hard copy.
Do you have emergency kits?
Is it safe for a patient?
Do you have a syringe for insulin?
Who is the managing director?
Tell me about the feeding tube.
What do you make?
Okay.
Yes.
Hmm.
I am from a hospital in Delhi.
My mother works as a nurse.
I am a doctor.
How long can I keep it?
What is the price?
It is for my hospital.
Can you repeat that?
Does it work without internet?
Is a wound drain sterile?
Do you make masks?
It has a funny smell, is that normal?
What are the storage conditions?
Is it used after an operation?
The meeting is on Friday.
Stop.
Wait a moment.""".split("\n")


class Moods(unittest.TestCase):
    def test_lines(self):
        self.assertGreaterEqual(len(GLAD) + len(SERIOUS) + len(NEUTRAL), 120)
        for want, lines in (("glad", GLAD), ("serious", SERIOUS), ("neutral", NEUTRAL)):
            for line in lines:
                for said in (line, line.lower().strip(".!?")):  # the ear does not always write the marks
                    self.assertEqual(mood(said), want, said)


if __name__ == "__main__":
    unittest.main()
