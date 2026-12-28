"""ACL-inspired envelopes for REPAIR interactions (not a complete FIPA platform)."""
ACTS = {
 'ANNOUNCEMENT':'CFP','BID':'PROPOSE','REFUSE':'REFUSE','AWARD':'ACCEPT_PROPOSAL',
 'REJECT_PROPOSAL':'REJECT_PROPOSAL','ACCEPT':'AGREE','REJECT':'FAILURE',
 'TIMEOUT_NOTICE':'FAILURE','COMPLETED':'INFORM','HEARTBEAT':'INFORM',
 'RESOURCE_REQUEST':'REQUEST','RESOURCE_GRANTED':'AGREE','RESOURCE_DENIED':'REFUSE',
 'COMMIT':'REQUEST','START':'INFORM','SERVICE_STATUS':'INFORM',
 'CHARGE_REQUEST':'REQUEST','CHARGE_GRANTED':'AGREE','CHARGE_RELEASE':'INFORM',
}
# Annotation traffic has its own seeded stream so additional ACL responses do not
# change transport jitter on pre-existing decisions.
FEEDBACK = frozenset(('REFUSE','REJECT_PROPOSAL','TIMEOUT_NOTICE'))


class Conversations:
    def __init__(self):
        self.awards={}
        self.charge={}
        self.deadlines={}

    def envelope(self, uid, sender, receiver, kind, payload):
        task=payload.get('task_id'); key=(task,payload.get('epoch'))
        auction=payload.get('auction_id')
        if kind=='ANNOUNCEMENT':
            self.deadlines[auction]=payload['close_tick']
        if kind=='AWARD':
            self.awards[key]=auction
        if task:
            conversation=auction or self.awards.get(key) or f'{task}/epoch/{key[1]}'
            protocol='repair-contract-net/1'
        elif kind.startswith('CHARGE_'):
            team=receiver if sender=='depot' else sender
            if kind=='CHARGE_REQUEST': self.charge[team]=f'charge/{team}/{uid}'
            conversation=self.charge.get(team,f'charge/{team}')
            protocol='repair-charging/1'
        else:
            conversation='service/'+str(payload.get('service',sender))
            protocol='repair-status/1'
        return dict(performative=ACTS.get(kind,'INFORM'), conversation_id=conversation,
                    protocol=protocol, ontology='repair-infrastructure/1',
                    reply_by=(self.deadlines.get(conversation) if kind=='ANNOUNCEMENT'
                              else payload.get('valid_until') if kind=='BID' else None))

