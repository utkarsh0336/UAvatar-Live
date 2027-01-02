import type { Mod } from "../model";
/** What each module has of its own: the lists that only its administration needs. Each list: name, singular, columns, rows. */
export interface Part { id: string; name: string; one: string; cols: string[]; rows: string[][]; note?: string }
export const PARTS: Record<Mod, Part[]> = {
  sales: [
    { id: "products", name: "Products", one: "product", cols: ["Product", "Company", "Cards", "State"], rows: [["Infusion pump AX-2", "Arvena Devices", "38", "Approved"], ["Syringe pump S-1", "Arvena Devices", "22", "Approved"], ["Autumn collection", "Brightloom Retail", "14", "Approved"], ["Gift cards", "Brightloom Retail", "6", "In review"], ["Office chairs", "Calder and Finch", "17", "Approved"]] },
    { id: "scope", name: "Knowledge scope", one: "rule", cols: ["Topic", "Holds for", "Rule", "State"], rows: [["Prices", "All companies", "Only from an approved card", "On"], ["Medical advice", "Arvena Devices", "Refused, sends to the service team", "On"], ["Other makers", "All companies", "No comparison by name", "On"], ["Delivery dates", "Brightloom Retail", "Says that the shop confirms it", "On"]] },
  ],
  education: [
    { id: "curricula", name: "Curricula", one: "curriculum", cols: ["Curriculum", "Years", "Languages", "State"], rows: [["Mathematics, primary", "1 to 6", "English, Hebrew, Arabic", "Approved"], ["Science, lower secondary", "7 to 9", "English, Hebrew", "Approved"], ["Reading, primary", "1 to 4", "English", "In review"]] },
    { id: "subjects", name: "Subjects", one: "subject", cols: ["Subject", "Chapters", "Lessons ready", "State"], rows: [["Fractions", "6", "26", "Approved"], ["Photosynthesis", "4", "11", "In review"], ["Geometry", "8", "31", "Approved"], ["Reading aloud", "5", "9", "In review"]] },
    { id: "classes", name: "Classes", one: "class", cols: ["Class", "School", "Students", "State"], rows: [["4B", "Oakmere School", "24", "Active"], ["7A", "Oakmere School", "27", "Active"], ["Year 4 Blue", "Tamarind Valley School", "28", "Active"], ["Test class", "Larkhill Academy", "8", "Trial"]] },
    { id: "teachers", name: "Teachers", one: "teacher", cols: ["Teacher", "School", "AI teacher", "State"], rows: [["Yael Mizrahi", "Oakmere School", "Eitan", "Active"], ["Farid Nasser", "Oakmere School", "Eitan", "Active"], ["Lakshmi Iyer", "Tamarind Valley School", "Eitan", "Active"]] },
    { id: "rooms", name: "Classrooms", one: "classroom", cols: ["Room", "School", "Equipment", "State"], rows: [["Room 12", "Oakmere School", "Smart board, camera, room microphone", "Online"], ["Room 3", "Oakmere School", "Smart board", "Online"], ["Blue room", "Tamarind Valley School", "Projector, room microphone", "Offline"]] },
    { id: "portals", name: "Existing portals", one: "portal", cols: ["Portal", "For", "What it does", "State"], note: "These four exist already in the education module and stay as they are. This panel only shows that they are there; day-to-day work is done in them.", rows: [["UMaster", "UAvatar staff", "Schools, plans, languages, who sees what", "Active"], ["School Master", "The school's office", "Timetable, rooms, people, approvals", "Active"], ["Teacher", "Teachers", "Lessons, live class, reports", "Active"], ["Student", "Students", "Classes, homework, questions", "Active"]] },
  ],
  training: [
    { id: "courses", name: "Courses", one: "course", cols: ["Course", "Institute", "Units", "State"], rows: [["Warehouse safety", "Kestrel Safety Training", "8", "In review"], ["Breathing and posture", "Stillwater Yoga Institute", "6", "Approved"], ["First week at work", "Meridian Learning", "5", "Approved"], ["Difficult conversations", "Meridian Learning", "7", "Approved"]] },
    { id: "trainers", name: "Trainers", one: "trainer", cols: ["Trainer", "Institute", "Works with", "State"], rows: [["Nikhil Joshi", "Stillwater Yoga Institute", "Jarvis", "Active"], ["Saskia de Wit", "Meridian Learning", "Jarvis", "Active"], ["Sean Brennan", "Kestrel Safety Training", "Jarvis", "Suspended"]] },
  ],
};
