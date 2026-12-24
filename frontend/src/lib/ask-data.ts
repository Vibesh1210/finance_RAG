/** The recorded questions for the Ask pages, read at build time. Never import this from an island. */
import { answerStart, type Question, type QuestionGroup } from './ask';
import { dataFile, recording } from './data';
import { page } from './links';
import { recordingIndexSchema } from './schemas';

const index = recordingIndexSchema.parse(dataFile('recordings/index'));

/** Each recording has its own address: /ask/<id>/ */
export const askAddress = (id: string) => page(`/ask/${id}/`);

/** All recordings, in the order of the groups. A question that is only planned has no file and is left out. */
export const askQuestions: (Question & { recorded: { at: string; code: string } })[] = index.groups.flatMap((group) =>
  index.recordings.filter((entry) => entry.group === group.id && entry.recorded).map((entry) => {
    const { response, request, recorded_at, code_version } = recording(entry.id);
    return {
      id: entry.id, group: group.id, teaches: entry.teaches, question: request.question, as_of: request.as_of,
      status: response.status, answer: answerStart(response), href: askAddress(entry.id),
      recorded: { at: recorded_at ?? '', code: code_version ?? 'not known' },
    };
  }));

export const askGroups: QuestionGroup[] = index.groups.filter((group) => askQuestions.some((entry) => entry.group === group.id));
