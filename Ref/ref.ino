float volt0 = 0;
float volt1 = 0;
const int pin36 = 36;
const int pin2 = 2;
int  contador = 0;
String LerSerial;
//void testeTensao();
//void testeCorrente();
void serial();
float mediaVolt();
float m_amps;


void setup() {

  Serial.begin(921600);
  //Serial.begin(115200);
  analogReadResolution(12);
  pinMode(36, INPUT);
  pinMode(2, INPUT);
  analogSetAttenuation(ADC_11db);


}

void loop() {
  if (Serial.available() > 0)
  {
    serial();
  }


  //if (contador == 500000)
  if (contador == 10000)
  {
    testeTensao();
    testeCorrente();
    contador = 0;
  }
  contador += 1;
  

}
void testeTensao()
{

  //volt0 = (analogRead(5)*(24.00/1023.00));
  volt0 = analogRead(pin36) * ( 3.3 / 4095.0);

  Serial.println("");
  Serial.print("Tensao medida --> ");
  Serial.print(volt0);
  Serial.print(" V");
  Serial.println("");

}

void testeCorrente()
{

  delay(50);
  //volt1 = (analogRead(A1)*(24.00/1023.0));
  volt1 = analogRead(pin2) * (3.3 / 4095.0);

  //  volt1 =  analogRead(39) * (3.3 / 4095.0);
  Serial.println(analogRead(36));
  Serial.println(analogRead(2));

  volt1 *= 1000.0;

  m_amps = (volt1 / 770); // valor da carga mais shunt.
  //  if (m_amps <= 0.35){
  //    m_amps = 0.0;
  //  }
  Serial.println("");
  Serial.print("Corrente medida --> ");
  Serial.print(m_amps);
  Serial.print(" mA");
  Serial.println("");
  Serial.print("Tensao no pino --> ");
  Serial.print(volt1 / 1000);
  Serial.print(" V");

}

void serial()
{

  LerSerial = Serial.readStringUntil('\n');
  Serial.println("");
  Serial.println(LerSerial);
  Serial.println("");




}

float mediaVolt()
{
  unsigned char i;
  float leitura = 0;

  for (i = 0; i < 100; i++)
  {
    leitura += pin2;


  }

  return (leitura / 100.0);

}