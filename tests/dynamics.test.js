import test from 'node:test'
import assert from 'node:assert/strict'
import {Drive,TICK} from '../src/drive.js'
import {heading,LENGTH,STAGE,random} from '../src/route.js'
import {setup} from '../src/chassis.js'
import {lineup} from '../src/motor.js'
import {roadWidth,barrierContact,vehicleContact} from '../src/contact.js'

const {abs,cos,sin,hypot,max,min}=Math
function fixture({car=0,start=0,traffic=false,assist='sport',wetness=1,mode='drive'}={}){
  const events=[]
  const s=new Drive((kind,data)=>events.push({kind,data}))
  s.trafficEnabled=traffic
  s.assist=assist
  s.wetness=wetness
  s.select(car)
  s.reset(start,mode)
  return {s,events,get:kind=>events.filter(e=>e.kind===kind).map(e=>e.data)}
}
function advance(s,seconds,inputs){
  for(let i=0;i<Math.round(seconds/TICK);i++)s.tick(inputs)
}
function near(a,b,tolerance=1e-8){
  assert.ok(abs(a-b)<=tolerance, a+' differs from '+b+' by more than '+tolerance)
}
function setSpeed(s,u){
  s.vel=u
  s.rpm=max(955,s.setRatio(true))
}
function frameMomentum(a,b){
  const p={north:0,east:0,energy:0}
  for(const body of [a,b]){
    const id=body===a?a.carId:b.id
    const u=body===a?a.vel:b.speed
    const v=body.sideVel,mass=lineup[id].weight
    const angle=heading(body.d)+body.yaw+(body===b&&b.sign<0?Math.PI:0)
    p.north+=mass*(u*cos(angle)-v*sin(angle))
    p.east+=mass*(u*sin(angle)+v*cos(angle))
    p.energy+=.5*mass*(u*u+v*v+setup[id].inertia*body.rot**2)
  }
  return p
}

test('A parked chassis stays quiet on a grade and cannot reverse through the start',()=>{
  const {s,get}=fixture({start:12911})
  advance(s,2.1)
  near(s.d,12911)
  near(s.l,1.38)
  near(s.pitch,0)
  assert.equal(s.started,false)
  assert.equal(get('start').length,0)
  s.reset()
  advance(s,2,{brake:1,turn:1})
  assert.equal(s.d,0)
  near(s.l,1.38)
  near(s.yaw,0)
  assert.equal(s.vel,0)
  assert.equal(s.gear,1)
  near(s.pitch,0)
  advance(s,2,{hand:1,turn:-1,throttle:1})
  near(s.d,0)
  near(s.l,1.38)
  near(s.yaw,0)
  assert.ok(s.rpm>4000&&s.slip<.02)
})

test('All three powertrains launch, shift and load their rear suspension differently',()=>{
  const times=[]
  for(let car=0;car<lineup.length;car++){
    const {s,get}=fixture({car})
    let peakPitch=0,peakTcs=0
    while(s.kmh<100&&s.time<7){
      s.tick({throttle:1})
      assert.ok(s.rpm>750&&s.rpm<=s.maxRPM)
      peakPitch=max(peakPitch,s.pitch)
      peakTcs=max(peakTcs,s.tcs)
    }
    assert.ok(s.kmh>=100&&s.time>2.3&&s.time<5.4)
    assert.ok(peakPitch>.012&&peakTcs>.14)
    assert.ok(s.gear>1&&get('shift').includes(1))
    assert.equal(get('start').length,1)
    assert.equal(get('impact').length,0)
    times.push(s.time)
  }
  assert.ok(times[0]<times[1]&&times[1]<times[2])
})

test('ABS preserves direction and wet tires require more distance on the same road',()=>{
  function stoppingDistance(car,wetness){
    const {s,get}=fixture({car,wetness,start:98})
    setSpeed(s,100/3.6)
    let absPeak=0,minPitch=0
    while(s.vel>.01&&s.time<5){
      s.tick({brake:1})
      absPeak=max(absPeak,s.abs)
      minPitch=min(minPitch,s.pitch)
    }
    assert.ok(s.vel<.02&&absPeak>.3&&minPitch<-.015)
    assert.ok(abs(s.yaw)<.2&&abs(s.l-1.38)<1.25)
    assert.equal(get('impact').length,0)
    return s.d-98
  }
  for(let car=0;car<3;car++){
    const dry=stoppingDistance(car,0)
    const wet=stoppingDistance(car,1)
    assert.ok(dry>24&&wet<47&&wet>dry*1.14)
  }
})

test('Brake hold selects reverse and throttle brings the gearbox back to first',()=>{
  const {s}=fixture({start:540})
  advance(s,.3,{brake:1})
  assert.equal(s.gear,1)
  assert.equal(s.vel,0)
  advance(s,1.7,{brake:1})
  assert.equal(s.gear,-1)
  assert.ok(s.vel< -4&&s.vel>=-12.1&&s.d<538)
  assert.equal(s.reverseLight,1)
  near(s.brakeLight,0)
  advance(s,1.7,{throttle:1})
  assert.equal(s.reverseLight,0)
  assert.ok(s.vel>2&&s.gear===1)
})

test('Speed changes steering lock and a short handbrake slide can be caught',()=>{
  function steeringAt(speed){
    const {s}=fixture({start:98})
    s.l=0
    setSpeed(s,speed)
    advance(s,.2,{turn:.82})
    assert.ok(s.lat>0&&s.roll>0)
    return s.steer
  }
  assert.ok(steeringAt(8)>steeringAt(28)*2.2)
  const {s,get}=fixture({start:98})
  s.l=-.8
  setSpeed(s,23)
  let peakSlide=0,peakSlip=0
  for(let i=0;i<240;i++){
    s.tick({turn:i<33? .85:i<68? -.44:0,hand:i<33?1:0,throttle:.26})
    if(i===28)assert.ok(s.hand>.9&&s.frontWheel!==s.rearWheel)
    peakSlide=max(peakSlide,abs(s.slide))
    peakSlip=max(peakSlip,s.slip)
  }
  assert.ok(peakSlide>.075&&peakSlip>.85)
  assert.ok(abs(s.slide)<.05&&s.slip<.1&&s.vel>14)
  assert.equal(get('impact').length,0)
})

test('Rail glances shed less momentum and report the correct side and contact frame',()=>{
  for(const side of [-1,1]){
    const {s,get}=fixture({start:98})
    setSpeed(s,25)
    s.l=side*(roadWidth(s.d,side)-s.car.edge+.055)
    s.sideVel=side*1.6
    barrierContact(s)
    const [hit]=get('impact')
    assert.ok(hit.scrape&&!hit.traffic&&!hit.critical&&s.scrape>.4)
    assert.equal(hit.side,side)
    assert.ok(hit.point[0]*side>.8&&hit.normal[0]*side>.96)
    near(hypot(...hit.normal),1)
    assert.ok(s.vel>23&&s.vel<25&&s.sideVel*side<1.6)
    assert.equal(hit.other,null)
    assert.equal(hit.penalty,0)
    assert.ok(abs(s.l)+s.car.edge<roadWidth(s.d,side)+.04)
  }
})

test('Offset car collisions conserve world momentum, dissipate energy and affect both bodies',()=>{
  for(const direction of [1,-1]){
    const {s,get}=fixture({start:98,traffic:true})
    const t=s.traffic[0]
    Object.assign(s,{vel:34,l:0,started:true})
    Object.assign(t,{speed:direction>0?13:19,l:.67,sign:direction,d:s.d+4.32,id:2,rot:0})
    const before=frameMomentum(s,t)
    vehicleContact(s,t)
    const after=frameMomentum(s,t)
    near(before.north,after.north,1e-6)
    near(before.east,after.east,1e-6)
    assert.ok(after.energy<before.energy*.91)
    assert.ok(abs(s.rot)>.25&&abs(t.rot)>.25)
    assert.ok(abs(s.l)<.1&&abs(t.l-.67)<.1)
    const [hit]=get('impact')
    assert.equal(hit.other,t)
    assert.ok(hit.traffic&&hit.closing>18&&hit.deltaV>7)
    assert.equal(hit.speed,34)
    assert.ok(hit.point[2]< -2&&hit.normal[2]<-.98)
    assert.ok(hit.otherPoint[2]*direction>2&&hit.otherNormal[2]*direction>.98)
    near(hypot(...hit.normal),1)
    near(hypot(...hit.otherNormal),1)
    near(hit.deltaV*s.car.weight,hit.otherDeltaV*lineup[t.id].weight,1e-7)
    assert.equal(hit.critical,direction<0)
    assert.equal(t.wrecked,direction<0)
    assert.ok(t.brake>0&&t.delay>0&&abs(t.pitch)>.01)
  }
})

test('A seeded sample of oblique contacts neither adds energy nor loses linear momentum',()=>{
  const {s}=fixture({traffic:true,start:98})
  const t=s.traffic[0],rng=random(18234)
  let contacts=0
  for(let n=0;n<640;n++){
    Object.assign(s,{
      carId:n%3,d:98,l:0,vel:12+rng()*48,sideVel:6*rng()-3,
      yaw:rng()*.49-.245,rot:rng()-.5,wrecked:false,contact:null,hitTimer:0
    })
    Object.assign(t,{
      id:Math.floor(rng()*3),speed:26*rng(),sideVel:2*rng()-1,l:rng()*3.8-1.9,
      sign:n%2?1:-1,d:98+3.99+rng()*.56,rot:rng()-.5,yaw:rng()*.4-.2,wrecked:false
    })
    const before=frameMomentum(s,t)
    vehicleContact(s,t)
    if(!s.contact)continue
    contacts++
    const after=frameMomentum(s,t)
    near(before.north,after.north,1e-6)
    near(before.east,after.east,1e-6)
    assert.ok(after.energy<=before.energy+.001)
    assert.ok(abs(s.contact.point[0])<s.car.edge+.06&&abs(s.contact.point[2])<2.45)
  }
  assert.ok(contacts>300)
})

test('A moving head-on crash never swaps lanes, and the repaired car can drive away',()=>{
  const {s,get}=fixture({start:98,traffic:true})
  const t=s.traffic[0]
  Object.assign(t,{id:0,speed:19,l:0,sign:-1,d:s.d+6.6,rot:0})
  s.traffic=[t]
  s.l=0
  setSpeed(s,31)
  s.updateTraffic(0)
  for(let step=0;step<620;step++){
    const d=s.d,l=s.l
    s.tick({throttle:1,turn:.3})
    assert.ok(hypot(s.d-d,s.l-l)<.35)
  }
  assert.equal(get('impact').filter(hit=>hit.critical).length,1)
  assert.ok(s.wrecked&&t.wrecked&&s.wreckTime>4.8)
  assert.ok(abs(s.vel)<.1&&abs(t.speed)<.1&&s.throttle===0)
  assert.equal(s.toggleCruise(),false)
  const d=s.d
  s.recover()
  assert.ok(s.d<=d&&abs(t.d-s.d)>=17.9)
  assert.ok(!s.wrecked&&!s.scrape&&!s.contact&&!s.damage&&!s.bodyWear&&!s.alignment)
  assert.equal(s.toggleCruise(),true)
  advance(s,18)
  assert.ok(s.d>t.d+50&&!s.wrecked)
  assert.equal(get('impact').length,1)
})

test('Trial hits, wreck recovery and voluntary repair charge the intended penalties once',()=>{
  const {s,get}=fixture({start:98,mode:'trial',traffic:true})
  assert.equal(s.toggleCruise(),false)
  assert.deepEqual(s.nearby,[])
  Object.assign(s,{l:1.7,yaw:.71})
  setSpeed(s,52)
  advance(s,.23,{throttle:1})
  const [hit]=get('impact')
  assert.ok(hit.critical&&hit.deltaV>=15&&s.wrecked)
  assert.equal(hit.penalty,8)
  assert.equal(s.penalty,8)
  s.recover()
  assert.equal(s.penalty,8)
  assert.equal(get('recover')[0].penalty,0)
  s.recover()
  assert.equal(s.penalty,11)
  assert.equal(get('recover')[1].penalty,3)
  s.impact(.74,1)
  assert.equal(s.penalty,11)
  s.impact(2,-1)
  assert.equal(s.penalty,12)
  near(s.timing,s.penalty+s.runTime)
})

test('A trial needs steering, starts with throttle and stops timing at the finish',()=>{
  const {s,get}=fixture({mode:'trial',assist:'tour'})
  advance(s,.5)
  assert.equal(s.runTime,0)
  advance(s,8,{throttle:1})
  assert.ok(s.penalty>0&&s.bodyWear>0&&get('impact').length>=1)
  assert.ok(abs(s.alignment)<=.05)
  near(s.runTime,8)
  s.reset(STAGE-1,'trial')
  assert.equal(s.valid,false)
  setSpeed(s,24)
  advance(s,.15)
  assert.equal(s.sector,1)
  assert.equal(get('split').length,1)
  near(s.sectorTimes[0],get('split')[0])
  s.reset(LENGTH-1,'trial')
  setSpeed(s,24)
  advance(s,.15)
  const time=s.timing
  assert.ok(s.finished&&s.d===LENGTH&&s.vel===0)
  advance(s,.4,{throttle:1})
  s.recover()
  assert.equal(get('finish').length,1)
  assert.equal(time,s.timing)
})

test('Following traffic queues behind a stopped vehicle without touching it',()=>{
  const {s,get}=fixture({start:8500,traffic:true})
  const queue=s.traffic.find(t=>t.sign===1&&t.d<s.d)
  advance(s,42)
  assert.ok(queue.active&&queue.speed<.05&&queue.brake>.9)
  assert.ok(s.d-queue.d>6&&s.d-queue.d<12)
  const angle=queue.yaw
  advance(s,3)
  near(queue.yaw,angle,.004)
  assert.ok(s.traffic.length<13)
  assert.equal(get('impact').length,0)
  s.toggleCruise()
  advance(s,7)
  assert.ok(queue.speed>6&&queue.d<s.d-5)
  s.tick({turn:.25})
  assert.equal(s.autopilot,false)
  assert.deepEqual(get('pilot'),[true,false])
})

test('Traffic responds to a stationary wreck independently of the player',()=>{
  const {s}=fixture({start:600,traffic:true})
  const [blocker,follower]=s.traffic
  Object.assign(blocker,{d:s.d+68,speed:0,sign:1,l:2,rot:0,wrecked:true})
  Object.assign(follower,{d:s.d+11,speed:22,sign:1,l:2,rot:0})
  s.traffic=[blocker,follower]
  s.updateTraffic(0)
  for(let i=0;i<2400;i++){
    s.tick()
    assert.ok(blocker.d-follower.d>5.8)
    assert.ok(!follower.wrecked&&follower.delay===0)
  }
  assert.ok(follower.speed<.05&&follower.brake>.9)
})

test('Changing cars preserves motion and transfers no damage to the new body',()=>{
  const {s}=fixture({start:1271,traffic:true})
  advance(s,1.3,{throttle:1})
  s.impact(6,1)
  assert.ok(s.bodyWear>.1)
  const {d,l,vel,time}=s
  s.select(1)
  assert.equal(s.car,lineup[1])
  assert.equal(s.time,time)
  near(s.d,d)
  near(s.l,l)
  near(s.vel,vel)
  assert.ok(!s.bodyWear&&!s.contact&&!s.damage&&!s.scrape)
  const old=s.traffic.slice()
  s.trafficEnabled=false
  s.updateTraffic(0)
  assert.equal(s.nearby.length,0)
  assert.ok(old.every(t=>!t.active))
  s.trafficEnabled=true
  s.updateTraffic(0)
  assert.ok(s.nearby.length>0&&s.nearby.every(t=>t.active&&abs(t.d-s.d)>40))
})

test('The critical threshold bypasses a weaker hit cooldown and only fires once',()=>{
  const {s,get}=fixture({mode:'trial'})
  s.tick({throttle:1})
  s.impact(14.99,1)
  assert.ok(!s.wrecked)
  s.impact(15,1)
  advance(s,.3,{throttle:1,turn:-1})
  s.impact(22,1)
  assert.ok(s.wrecked&&s.wreckTime>.29&&s.throttle===0)
  assert.equal(get('impact').filter(hit=>hit.critical).length,1)
  assert.equal(s.penalty,9)
})

test('Frame grouping preserves the 120 Hz physics and repeatable steering response',()=>{
  const a=fixture({traffic:true}).s
  const b=fixture({traffic:true}).s
  for(let i=0;i<162;i++){
    const input={throttle:i<126?1:0,turn:i>64&&i<79? -.65:0,brake:i>=129? .64:0}
    for(let j=0;j<4;j++)a.tick(input)
    b.tick(input,1/30)
  }
  for(const key of ['d','l','vel','sideVel','yaw','rot','rpm','wheel','time'])near(a[key],b[key])
  near(a.traffic[0].d,b.traffic[0].d)
})

test('Rapid changes to all controls keep body motion finite and inside the road corridor',()=>{
  const rng=random(3819)
  for(let i=0;i<9;i++){
    const {s}=fixture({start:250+rng()*22500,car:i%3,traffic:true,assist:i%2?'tour':'sport',wetness:rng()})
    setSpeed(s,19+rng()*46)
    let input
    for(let j=0;j<760;j++){
      if(j%27===0)input={turn:rng()*2-1,hand:rng()<.13?1:0,throttle:rng()<.62?1:0,brake:rng()<.12?1:0}
      const d=s.d,l=s.l
      s.tick(input)
      assert.ok(Number.isFinite(s.vel+s.sideVel+s.rpm+s.yaw+s.ay+s.ax+s.roll+s.pitch+s.rot+s.slip+s.tcs+s.abs+s.camYaw))
      assert.ok(abs(s.l)<3.9&&abs(s.yaw)<1.45)
      assert.ok(hypot(s.d-d,s.l-l)<.89)
      if(s.wrecked&&s.wreckTime>1.5)s.recover()
    }
  }
})

for(let car=0;car<3;car++)for(const traffic of [false,true]){
  const title='Cruise completes all six wet sectors in the '+lineup[car].name+(traffic?' with two-way traffic':' on an empty road')
  test(title,()=>{
    const {s,get}=fixture({car,traffic,assist:'sport'})
    assert.equal(s.toggleCruise(),true)
    let separation=Infinity,fleet=0
    for(let i=0;i<120*1800&&!s.finished;i++){
      s.tick()
      fleet=max(fleet,s.traffic.length)
      for(const other of s.nearby){
        if(abs(other.d-s.d)<4.4)separation=min(separation,abs(s.l-other.l))
      }
    }
    assert.ok(s.finished&&s.d===LENGTH&&!s.wrecked&&!s.valid)
    assert.equal(get('impact').length,0)
    assert.equal(get('split').length,5)
    assert.equal(get('finish').length,1)
    assert.equal(s.sectorTimes.length,6)
    near(s.sectorTimes.reduce((sum,n)=>sum+n,0),s.timing)
    assert.ok(s.peak>110&&s.peak<130)
    assert.ok(fleet<=15&&separation>2.4)
    if(traffic)assert.ok(s.passes>=4&&get('pass').length===s.passes)
    else assert.equal(s.passes,0)
  })
}
