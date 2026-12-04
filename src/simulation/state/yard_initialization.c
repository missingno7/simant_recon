/*
 * Defines yard creature coordinates, animation counters and timing shared by initialization, movement and drawing. GlobalKey has no established DOS writer.
 * File name and folder are ours, inferred from the DOS routines or storage defined here.
 * DOS references: resident data extension (section 27), registered frames 50F6. Source-owned
 * storage; original placement, owning file and completeness are unproven.
 * Windows: unknown; this storage file has no functions to pair.
 * Build profile: msc600ax; /AL /Os /Gs.
 */

/* Absolute earliest cat retry/respawn time.
 * MacTickCount clock ticks: retry now+200; departure now+600. */
long far CatDelay;
/* Earliest bird spawn/retry iteration.
 * main_iteration_count units; retry+20, boundary departure+30. */
long far BirdDelay;
/* Expiry time of boy speech balloon.
 * Absolute MacTickCount ticks; SendBoyMsg sets now+300. */
long far BoyMsgCnt;
/* Boy mowing mode flag.
 * Boolean. */
int far BoyIsMowing;
/* Cat update/animation age.
 * First increments modulo4096; stationary state increments a SECOND time; reset on stationary entry/exit. */
int far CatCycle;
/* Boy yard-patch location derived from pixel position.
 * x=(BoyX+BoyY-200)/28,y=(BoyY-38)/10; outside clamps x0..11,y0..15. */
int far BoyPy;
/* Cat sprite/frame selector.
 * Walking0..5, stationary10..12, departure20..29, then0/off. */
int far CatFrame;
/* Boy yard-patch location derived from pixel position.
 * x=(BoyX+BoyY-200)/28,y=(BoyY-38)/10; outside clamps x0..11,y0..15. */
int far BoyPx;
/* Previous Full Game sweep occupied-patch totals for elimination transition detection.
 * Init1; copied ColonyTotalBlack/Red only in CurGameType2. */
int far LastColonyPopB;
/* Previous Full Game sweep occupied-patch totals for elimination transition detection.
 * Init1; copied ColonyTotalBlack/Red only in CurGameType2. */
int far LastColonyPopR;
/* Surface foot origin derived from boy pixel remainder and alternating offset.
 * Nominal x=((pixel remainder*4)+6)&127 plus optional +/-6; y=((remainder+1)*6)&63 plus optional +/-6; can exceed nominal bounds. */
int far FootY;
/* Mower surface origin, before alternating foot offset.
 * Surface tiles; FootX/Y + footDx/Dy by BoyDir. */
int far MowX;
/* Mower surface origin, before alternating foot offset.
 * Surface tiles; FootX/Y + footDx/Dy by BoyDir. */
int far MowY;
/* Dog anchor in yard picture pixels.
 * Init(250,150); steps dogA/dogB indexed DogDir. */
int far DogX;
/* Dog anchor in yard picture pixels.
 * Init(250,150); steps dogA/dogB indexed DogDir. */
int far DogY;
/* Dog sprite selector.
 * 0..11 walking,100..103 barking. */
int far DogFrame;
/* Dog motion/animation table index.
 * 0..3 walking cardinal;4 and5 stationary barking animations; offsets dogD=100,102. */
int far DogDir;
/* Dog heading-change countdown.
 * Init2; predecrement if<0 reload4; barking changes reload6. */
int far DogTurnCnt;
/* Yard update phase.
 * Init=-1; DoSimYard increments then wraps at >=1024; normal0..1023. */
int far YardCycle;
/* Sweeps since last queen-storage release attempt.
 * SimColonies (once32 yard calls) units; increments until >SRand8()+10 then reset0. */
int far SwarmDelayB;
/* Sweeps since last queen-storage release attempt.
 * SimColonies (once32 yard calls) units; increments until >SRand8()+10 then reset0. */
int far SwarmDelayR;
/* Alternating bird wing animation frame.
 * 0..1. */
int far BirdFrame;
/* Bird state.
 * 0 absent,1 approaching swarm,2 departing. */
int far BirdOn;
/* Boy speech balloon visible flag.
 * Boolean. */
int far BoyMessOn;
/* Boy speech string index.
 * Init=-1, ordinary producers0..22; SendBoyMsg rejects only >22 (negative argument not guarded). */
int far BoyMsgOffset;


int far DogPx;
int far DogPy;
long far DogBarkDelay;
int far BirdX;
int far BirdY;
int far BirdGoalX;
int far BirdGoalY;
int far LastMowX;
int far LastMowY;
/* Yard movement tests this word against 0xa8 and 0x8d; no DOS writer is established. */
int far GlobalKey;
