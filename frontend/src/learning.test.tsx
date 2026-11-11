import { fireEvent, render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Quiz } from './Knowledge';
import { learning } from './learning';
import type { Profile } from './api';
import { newCommandKey } from './api';
import { Flow } from './components';

const profile={chapter:12,title:'Diagnostic Results Context Server',concept:'Resource Engineering and Resource Templates',domain:'Healthcare Diagnostics',entities:['Patient token','encounter','test','result','specimen','reference range'],personas:['clinician','lab technician','patient'],capabilities:[{name:'patient_results',description:'Patient-scoped result resources',server:'primary'}],servers:['primary'],read_only:true,workflow:'diagnostics-review',accent:'#34746c',policy:'Patient and encounter scope',limitations:['Synthetic only'],parameter_schema:{properties:{}},example_parameters:{}} satisfies Profile;
describe('Chapter learning requirements',()=>{
  it('creates secure idempotency keys without requiring randomUUID',()=>{const first=newCommandKey();expect(first).toMatch(/^[a-f0-9]{48}$/);expect(newCommandKey()).not.toBe(first);});
  const topics=learning(profile);
  for(const topic of topics)it(`has seven valid questions for ${topic.label}`,()=>{expect(topic.questions).toHaveLength(7);for(const item of topic.questions){expect(item.options).toHaveLength(3);expect(item.options[item.correct]).toBeTruthy();expect(item.explanation.length).toBeGreaterThan(20);}});
  it('includes every requested dedicated menu',()=>{expect(topics.map(topic=>topic.label)).toEqual(expect.arrayContaining(['About this Project','Explain the Code','Tools & Frameworks','Term Glossary']));});
  it('scores all answers and resets',()=>{const topic=topics[0];render(<Quiz topic={topic}/>);expect(screen.getByRole('button',{name:'Check answers'})).toBeDisabled();topic.questions.forEach((item,index)=>fireEvent.click(within(screen.getAllByRole('group')[index]).getByRole('radio',{name:item.options[item.correct]})));fireEvent.click(screen.getByRole('button',{name:'Check answers'}));expect(screen.getByText('7 of 7 correct')).toBeInTheDocument();fireEvent.click(screen.getByRole('button',{name:'Try again'}));expect(screen.getByText('0 of 7 answered')).toBeInTheDocument();});
  it('labels the architecture infographic',()=>{render(<Flow/>);expect(screen.getByRole('img',{name:/Request flow/})).toBeInTheDocument();});
});