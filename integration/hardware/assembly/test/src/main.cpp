// Standalone bench test. No radio, no flash writes to persist calibration.
#include <Arduino.h>
#define LGFX_USE_V1
#include <LovyanGFX.hpp>
#include <cmath>
#include <cstdlib>
#include <cstring>

constexpr int DT=4, SCK_HX=5, BUZZ=18;
constexpr int buttons[]={6,7,16,17};
constexpr int CS=10,MOSI_LCD=11,CLK_LCD=12,MISO_LCD=13,DC=14,RST_LCD=21;
constexpr int TCS=9,TCLK=39,TDIN=40,TDO=41,TIRQ=42;
const char *names[]={"UP","DOWN","OK","BACK"};
class Panel : public lgfx::LGFX_Device {
  lgfx::Bus_SPI bus;
#ifdef USE_ST7789
  lgfx::Panel_ST7789 panel;
#else
  lgfx::Panel_ILI9341 panel;
#endif
public:
  Panel(){
    auto b=bus.config();
    b.spi_host=SPI2_HOST;
    b.spi_mode=0; b.freq_write=8000000; b.freq_read=2000000;
    b.pin_sclk=CLK_LCD; b.pin_mosi=MOSI_LCD; b.pin_miso=MISO_LCD; b.pin_dc=DC;
    bus.config(b); panel.setBus(&bus);
    auto p=panel.config();
    p.pin_cs=CS; p.pin_rst=RST_LCD; p.pin_busy=-1;
    p.memory_width=p.panel_width=240; p.memory_height=p.panel_height=320;
    p.readable=false;
    panel.config(p); setPanel(&panel);
  }
} lcd;

portMUX_TYPE hxLock=portMUX_INITIALIZER_UNLOCKED;
// A / gain 128. Limit clock high time, then verify that DOUT releases after pulse 25.
bool sample(int32_t &out){
  if(digitalRead(DT)) return false;
  uint32_t n=0;
  portENTER_CRITICAL(&hxLock);
  delayMicroseconds(1);
  for(int i=0;i<25;i++){
    digitalWrite(SCK_HX,HIGH);
    delayMicroseconds(1);
    if(i<24) n=(n<<1)|digitalRead(DT);
    digitalWrite(SCK_HX,LOW);
    delayMicroseconds(1);
  }
  bool released=digitalRead(DT);
  portEXIT_CRITICAL(&hxLock);
  if(!released) return false;
  out=(n&0x800000u)?(int32_t)n-16777216:(int32_t)n;
  return true;
}

int readTouch(uint8_t cmd){
  digitalWrite(TCS,LOW);
  int bits=0;
  for(int i=0;i<24;i++){
    digitalWrite(TDIN,i<8 && (cmd&(128>>i)));
    delayMicroseconds(2);digitalWrite(TCLK,HIGH);delayMicroseconds(2);
    if(i>=8) bits=(bits<<1)|digitalRead(TDO);
    digitalWrite(TCLK,LOW);
  }
  digitalWrite(TCS,HIGH);return (bits>>3)&4095;
}
constexpr int N=10;
int32_t samples[N]={},raw=0;
int count=0,pos=0;
bool haveZero=false,touch=false,saturated=false;
double zero=0,factor=0;
uint32_t lastData=0,printed=0,changed[4]={};
int keys=0,prev=0;
char command[32];
int used=0;
bool overflow=false;
double average(){
  int64_t sum=0;
  for(int i=0;i<N;i++)sum+=samples[i];
  return double(sum)/N;
}
enum class Screen { Menu, Timer, Scale, Buttons };
Screen screen = Screen::Menu;
constexpr const char *menuTitles[] = {"Timer", "Scale", "Buttons"};
constexpr const char *menuDetails[] = {"Start, pause, reset", "Live weight and tare", "Check all four keys"};
int selected = 0;
bool redraw = true;
bool running = false;
uint32_t startedAt = 0, elapsed = 0;
uint32_t lastFrame = 0;
constexpr uint16_t background = 0x1146, panel = 0x2249, accent = 0xB6D1;
constexpr uint16_t foreground = 0xF7BD, muted = 0x9D55, darkText = 0x0904;

const char *screenName() {
  if (screen == Screen::Menu) return "Menu";
  return menuTitles[static_cast<int>(screen)-1];
}

void onPress(int key, uint32_t now) {
  if (screen == Screen::Menu) {
    if (key == 0) selected = (selected + 2) % 3;
    if (key == 1) selected = (selected + 1) % 3;
    if (key == 2) screen = static_cast<Screen>(selected + 1);
  } else if (key == 3) {
    screen = Screen::Menu;
  } else if (screen == Screen::Timer) {
    if (key == 2) {
      if (running) elapsed += now - startedAt;
      else startedAt = now;
      running = !running;
    }
    if (key == 1) {
      running = false;
      elapsed = 0;
    }
  } else if (screen == Screen::Scale && key == 2 && count == N && now-lastData <= 750) {
    zero = average();
    haveZero = true;
    count = 0;
    Serial.printf("Zero %.1f\n",zero);
  }
  redraw = true;
}

void label(const char *text, int x, int y, uint16_t color, const lgfx::IFont &font) {
  lcd.setTextColor(color);
  lcd.setFont(&font);
  lcd.drawString(text,x,y);
}

void drawInterface(uint32_t now) {
  if (redraw) {
    lcd.fillScreen(background);
    lcd.fillRect(16,18,4,12,accent);
    label("PRECISION BREWER",28,16,accent,fonts::Font2);
    label(screenName(),16,45,foreground,fonts::Font4);
    lcd.drawFastHLine(16,81,208,panel);
    if (screen == Screen::Menu) {
      for (int i=0;i<3;i++) {
        int y=95+i*59;
        bool active=i==selected;
        lcd.fillRoundRect(16,y,208,50,7,active?accent:panel);
        label(menuTitles[i],28,y+4,active?darkText:foreground,fonts::Font4);
        label(menuDetails[i],29,y+30,active?darkText:muted,fonts::Font2);
        if (active) label(">",201,y+16,darkText,fonts::Font2);
      }
      label("UP / DOWN         OK Open",16,287,muted,fonts::Font2);
    } else if (screen == Screen::Timer) {
      lcd.fillRoundRect(16,107,208,125,9,panel);
      label("OK Start / Pause",16,251,accent,fonts::Font2);
      label("DOWN Reset        BACK Menu",16,285,muted,fonts::Font2);
    } else if (screen == Screen::Scale) {
      lcd.fillRoundRect(16,107,208,125,9,panel);
      label("OK Tare                 BACK Menu",16,251,accent,fonts::Font2);
      label("USB: c 100 to calibrate",16,285,muted,fonts::Font2);
    } else {
      label("Hold a key to see it light up.",16,88,muted,fonts::Font2);
      label("BACK returns to menu",16,285,muted,fonts::Font2);
    }
  }

  if (screen == Screen::Timer) {
    char timeText[20];
    uint32_t seconds=(elapsed+(running?now-startedAt:0))/1000;
    snprintf(timeText,sizeof(timeText),"%02lu:%02lu",
             static_cast<unsigned long>(seconds/60),static_cast<unsigned long>(seconds%60));
    lcd.fillRect(29,125,182,87,panel);
    label(timeText,53,134,foreground,fonts::Font6);
    label(running?"RUNNING":(elapsed?"PAUSED":"READY"),31,186,accent,fonts::Font2);
  } else if (screen == Screen::Scale) {
    char value[22];
    const char *status;
    if (now-lastData>750) {
      strcpy(value,"--");
      status="HX711 not connected";
    } else if (saturated) {
      strcpy(value,"--");
      status="Check sensor load/wiring";
    } else if (count<N) {
      strcpy(value,"--");
      status="Reading sensor";
    } else if (factor && haveZero) {
      snprintf(value,sizeof(value),"%.1f g",(average()-zero)/factor);
      status="CALIBRATED";
    } else {
      snprintf(value,sizeof(value),"%ld",long(raw));
      status="RAW ADC  /  not grams";
    }
    lcd.fillRect(29,126,182,85,panel);
    label(value,30,137,foreground,lcd.textWidth(value,&fonts::Font4)<=178 ? fonts::Font4 : fonts::Font2);
    label(status,30,188,accent,fonts::Font2);
  } else if (screen == Screen::Buttons && redraw) {
    for (int i=0;i<4;i++) {
      int y=115+i*37;
      bool held=keys&(1<<i);
      lcd.fillRoundRect(16,y,208,31,6,held?accent:panel);
      label(names[i],28,y+7,held?darkText:foreground,fonts::Font2);
      label(held?"PRESSED":"READY",137,y+7,held?darkText:muted,fonts::Font2);
    }
  }
  redraw = false;
}

void handle(){
  if(!strcmp(command,"ui")){
    Serial.printf("UI %s | selected %s | timer %s\n",screenName(),menuTitles[selected],running?"running":"idle");
    return;
  }
  if(!strcmp(command,"b")){
    digitalWrite(BUZZ,HIGH);delay(80);digitalWrite(BUZZ,LOW);
    Serial.println("BUZZ 80 ms");return;
  }
  if(!strcmp(command,"x")){
    touch=!touch;if(touch)readTouch(0x90);
    Serial.printf("Touch %s\n",touch?"on":"off");return;
  }
  if(!strcmp(command,"z")||!strncmp(command,"c ",2)){
    if(count<N || (millis()-lastData)>750){Serial.println("Need 10 good samples");return;}
    if(command[0]=='z'){
      zero=average();haveZero=true;count=0;
      Serial.printf("Zero %.1f\n",zero);return;
    }
    char *end=nullptr;
    double ref=strtod(command+2,&end);
    if(!haveZero || *end || !std::isfinite(ref) || ref<=0 || fabs(average()-zero)<100){
      Serial.println("Tare first. Use c <grams> with a stable load");return;
    }
    factor=(average()-zero)/ref;
    Serial.printf("Counts/g = %.6f\n",factor);return;
  }
  Serial.println("z tare | c 100 calibrate at 100 g | b beep | x toggle XPT2046 | ui screen status");
}
void setup(){
  pinMode(BUZZ,OUTPUT); digitalWrite(BUZZ,LOW);
  pinMode(SCK_HX,OUTPUT);digitalWrite(SCK_HX,LOW);pinMode(DT,INPUT_PULLUP);
  for(int i:buttons)pinMode(i,INPUT_PULLUP);
  pinMode(TCS,OUTPUT);digitalWrite(TCS,HIGH);
  pinMode(TCLK,OUTPUT);digitalWrite(TCLK,LOW);pinMode(TDIN,OUTPUT);
  pinMode(TDO,INPUT_PULLUP);pinMode(TIRQ,INPUT_PULLUP);
  Serial.begin(115200);Serial.println("Precision Brewer | bench test | ? for help");
  lcd.init();
  lcd.setRotation(0);
  drawInterface(millis());
}
void loop(){
  uint32_t now=millis();
  if(now-lastData>750) count=0;
  if(sample(raw)){
    lastData=now;
    saturated=(raw<=-8388608 || raw>=8388607);
    if(saturated)count=0;
    else{samples[pos]=raw;pos=(pos+1)%N;if(count<N)count++;}
  }
  for(int i=0;i<4;i++){
    int bit=1<<i;bool down=!digitalRead(buttons[i]);
    if(down!=bool(prev&bit)){prev^=bit;changed[i]=now;}
    if(down!=bool(keys&bit) && now-changed[i]>=25){
      keys^=bit;Serial.printf("%s %s\n",names[i],down?"DOWN":"UP");
      if (down) onPress(i,now);
      if (screen == Screen::Buttons) redraw = true;
    }
  }
  while(Serial.available()){
    char ch=Serial.read();
    if(ch=='\r'||ch=='\n'){
      if(used && !overflow){command[used]=0;handle();}
      used=0;overflow=false;
    }else if(used<31)command[used++]=ch;else overflow=true;
  }
  if(now-printed>=250){
    printed=now;
    char line[30];
    if(now-lastData>750) strcpy(line,"HX: NO DATA");
    else if(saturated)strcpy(line,"HX: SATURATED");
    else if(count==0)strcpy(line,"HX: WAIT");
    else snprintf(line,sizeof(line),"RAW %ld",long(raw));
    Serial.print(line);
    if(factor!=0 && count==N)snprintf(line,sizeof(line),"%9.2f g",(average()-zero)/factor);
    else strcpy(line,"");
    Serial.printf(" %s  Keys:",line);
    for(int i=0;i<4;i++){
      bool down=keys&(1<<i);
      if(down)Serial.printf(" %s",names[i]);
    }
    strcpy(line,"");
    if(touch && !digitalRead(TIRQ)){
      int x=readTouch(0xd0),y=readTouch(0x90);
      snprintf(line,sizeof(line),"T %d %d",x,y);
    }
    Serial.printf(" %s\n",line);
  }
  uint32_t refreshPeriod = screen == Screen::Timer ? 1000 : 250;
  bool liveScreen = screen == Screen::Timer || screen == Screen::Scale;
  if (redraw || (liveScreen && now-lastFrame>=refreshPeriod)) {
    lastFrame=now;
    drawInterface(now);
  }
  delay(2);
}
