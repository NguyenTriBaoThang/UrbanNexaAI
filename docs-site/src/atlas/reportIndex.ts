import english from './report.en.json'
const sections: Record<string, { title: string; summary?: string }> = english
export const reportEntry = (title: string) => sections[title.split(' ')[0]]
